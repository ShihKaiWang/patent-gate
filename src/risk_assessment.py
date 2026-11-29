# -*- coding: utf-8 -*-
"""
三要件風險評估模組
輸入：草稿全文 + 前案搜尋結果
輸出：產業利用性 / 新穎性 / 進步性（或創作性）三燈號 + 說明
"""

import re
from dataclasses import dataclass
from typing import List, Optional

@dataclass
class RiskResult:
    criterion: str       # "產業利用性" | "新穎性" | "進步性" | "創作性"
    light: str           # "green" | "yellow" | "red"
    score: float         # 0.0 ~ 1.0（風險指數，越高風險越大）
    summary: str         # 簡短說明
    details: str         # 詳細分析
    law_ref: str


LIGHT_EMOJI = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
LIGHT_LABEL = {"green": "低風險", "yellow": "中風險（建議補強）", "red": "高風險（建議諮詢專利師）"}

# 法定排除標的關鍵字（產業利用性用）
EXCLUDED_SUBJECTS = {
    "invention": ["診斷方法", "治療方法", "手術方法", "動植物品種", "人體複製", "純數學", "商業規則"],
    "new_model": ["方法", "步驟", "軟體", "演算法"],
    "design":   ["純功能造形", "純藝術創作", "電路布局"],
}

# 進步性容易被認為「輕易完成」的情形
OBVIOUS_INDICATORS = [
    "簡單", "直接", "顯而易見", "習知技術", "常見做法",
    "慣用", "普通", "一般",
]


def assess_all(patent_type: str, text: str, prior_art: List[dict]) -> List[RiskResult]:
    results = []
    results.append(_assess_industrial_applicability(patent_type, text))
    results.append(_assess_novelty(patent_type, text, prior_art))
    if patent_type == "design":
        results.append(_assess_creativity(text, prior_art))
    else:
        results.append(_assess_inventive_step(text, prior_art))
    return results


# ── 產業利用性 ────────────────────────────────────────────────

def _assess_industrial_applicability(patent_type: str, text: str) -> RiskResult:
    excluded = EXCLUDED_SUBJECTS.get(patent_type, [])
    found = [kw for kw in excluded if kw in text]

    # 可據以實現：說明書是否有具體實施例
    has_embodiment = any(kw in text for kw in ["實施例", "實施方式", "實施態樣", "具體實施"])

    if found:
        return RiskResult(
            criterion="產業利用性",
            light="red",
            score=0.9,
            summary=f"偵測到法定不予專利標的：{'、'.join(found)}",
            details=(
                f"草稿中含有「{'、'.join(found)}」等字詞，可能觸及法定不予專利標的。"
                "請確認請求項是否以具體技術手段（裝置/系統）撰寫，而非直接主張抽象方法或商業規則。"
            ),
            law_ref="專利法第24條（不予發明專利之標的）",
        )
    elif not has_embodiment:
        return RiskResult(
            criterion="產業利用性",
            light="yellow",
            score=0.5,
            summary="未偵測到具體實施例，建議補充",
            details="說明書未見「實施例」、「實施方式」等具體描述。審查委員可能以「無法據以實現」為由核駁，請補充至少一個完整實施例（含元件、連接關係、操作步驟與功效）。",
            law_ref="專利法第26條第1項（充分揭露）",
        )
    else:
        return RiskResult(
            criterion="產業利用性",
            light="green",
            score=0.1,
            summary="具備可實現性，未偵測到法定排除標的",
            details="草稿含具體實施例且未觸及法定不予專利標的，產業利用性初步符合。",
            law_ref="專利法第22條第1項（產業利用性）",
        )


# ── 新穎性 ────────────────────────────────────────────────────

def _assess_novelty(patent_type: str, text: str, prior_art: List[dict]) -> RiskResult:
    if not prior_art:
        return RiskResult(
            criterion="新穎性",
            light="yellow",
            score=0.4,
            summary="前案資料不足，無法完整評估",
            details="未找到相似前案（可能因草稿過短或關鍵字不足）。建議至智慧局專利檢索系統進行完整人工檢索。",
            law_ref="專利法第22條第1項（新穎性）",
        )

    top_sim = prior_art[0]["similarity"]

    # 優惠期提醒：檢查是否提及「公開」「發表」「展示」
    grace_risk = any(kw in text for kw in ["已公開", "曾發表", "論文", "展示", "公告", "發表於"])

    if top_sim >= 0.6:
        light = "red"
        score = top_sim
        summary = f"與前案 {prior_art[0]['id']} 相似度達 {top_sim:.0%}，新穎性風險高"
        details = (
            f"最相似前案「{prior_art[0]['name']}」（{prior_art[0]['id']}）相似度 {top_sim:.2f}。"
            "建議仔細比對獨立項技術特徵與前案揭露內容，若存在重疊請考慮縮小請求項範圍或強化差異特徵。"
        )
    elif top_sim >= 0.35:
        light = "yellow"
        score = top_sim
        summary = f"與前案有部分重疊（最高相似度 {top_sim:.0%}），建議補強差異特徵"
        details = (
            f"前案「{prior_art[0]['name']}」有一定技術重疊。請在說明書中明確說明本案與前案之技術差異，"
            "並於【先前技術】段落引用前案、說明其缺點與本案改善之處。"
        )
    else:
        light = "green"
        score = top_sim
        summary = f"與示範前案相似度較低（最高 {top_sim:.0%}），初步新穎性風險低"
        details = "示範資料庫未發現高度相似前案。請注意：本資料庫為示範性質，建議仍至 TIPO 進行完整檢索（含非專利文獻）。"

    if grace_risk:
        details += "\n⚠️ 草稿中疑似提及技術已公開，請確認是否在優惠期內（發明12個月、設計6個月，專利法第22條第3項）。"

    return RiskResult(
        criterion="新穎性",
        light=light,
        score=score,
        summary=summary,
        details=details,
        law_ref="專利法第22條第1項（新穎性）",
    )


# ── 進步性 ────────────────────────────────────────────────────

def _assess_inventive_step(text: str, prior_art: List[dict]) -> RiskResult:
    # 檢查是否有「功效」描述
    has_effect = any(kw in text for kw in ["功效", "優點", "改善", "提升", "減少", "增加", "節省", "有利"])
    # 檢查是否有「輕易完成」跡象
    obvious_found = [kw for kw in OBVIOUS_INDICATORS if kw in text]

    top_sim = prior_art[0]["similarity"] if prior_art else 0.0

    if top_sim >= 0.5 and not has_effect:
        light = "red"
        summary = "與前案相似度高且缺乏功效論述，進步性風險高"
        details = (
            "請求項技術特徵與前案高度重疊，且說明書未明確記載相較先前技術之有利功效。"
            "審查委員可能認定為「簡單置換」或「拼湊」。建議於【發明內容】與【實施方式】補充具體量化功效數據或比較實施例。"
        )
    elif top_sim >= 0.3 or not has_effect:
        light = "yellow"
        summary = "建議強化差異技術之功效論述"
        details = (
            "說明書中「有利功效」描述不足，或與前案存在部分重疊。"
            "建議補充：(1) 與最接近前案之技術差異特徵；(2) 此差異帶來的具體功效（最好附數值比較）；(3) 此組合對本技術領域人士而言是否具非顯而易見性。"
        )
    else:
        light = "green"
        summary = "初步進步性風險低，請確認功效論述完整"
        details = "草稿含功效描述且與前案相似度較低。請確認【發明內容】中有明確的功效說明，並於【實施方式】提供支持數據或實驗結果。"

    if obvious_found:
        details += f"\n⚠️ 注意：草稿中出現「{'、'.join(obvious_found)}」等用語，可能使審查委員認為技術特徵為習知，建議修改措辭。"

    return RiskResult(
        criterion="進步性",
        light=light,
        score=top_sim,
        summary=summary,
        details=details,
        law_ref="專利法第22條第2項（進步性）",
    )


# ── 創作性（設計專利） ─────────────────────────────────────────

def _assess_creativity(text: str, prior_art: List[dict]) -> RiskResult:
    top_sim = prior_art[0]["similarity"] if prior_art else 0.0
    has_visual_effect = any(kw in text for kw in ["視覺效果", "美觀", "新穎外觀", "特異", "識別性"])

    if top_sim >= 0.55:
        light = "red"
        summary = f"與前案外觀相似度高（{top_sim:.0%}），創作性風險高"
        details = "偵測到高度相似前案。設計創作性要求整體外觀對普通消費者應產生不同之視覺印象。請考慮修改設計使外觀差異更顯著。"
    elif top_sim >= 0.3 or not has_visual_effect:
        light = "yellow"
        summary = "建議強化特異視覺效果之說明"
        details = "請在設計說明中明確描述本設計相較先前設計之特異視覺特徵，以支持創作性。"
    else:
        light = "green"
        summary = "初步創作性風險低"
        details = "與示範前案視覺差異較大，初步符合創作性要求。請至 TIPO 完整確認。"

    return RiskResult(
        criterion="創作性",
        light=light,
        score=top_sim,
        summary=summary,
        details=details,
        law_ref="專利法第122條（設計創作性）",
    )


# ── 格式化輸出 ────────────────────────────────────────────────

def format_risk_md(results: List[RiskResult]) -> str:
    lines = ["### ⚖️ 三要件風險評估\n"]
    lines.append(
        "> ⚠️ **免責聲明**：本評估為輔助參考，不構成法律意見，不能取代專利師之專業判斷。"
        "涉及個案實質判斷（進步性、充分揭露等）請攜稿諮詢合格專利師。\n"
    )

    overall_lights = [r.light for r in results]
    if "red" in overall_lights:
        overall = "🔴 整體風險：**高風險** — 建議修正後諮詢專利師"
    elif "yellow" in overall_lights:
        overall = "🟡 整體風險：**中風險** — 建議補強後再送件"
    else:
        overall = "🟢 整體風險：**低風險** — 仍建議完整人工檢索確認"

    lines.append(f"{overall}\n")
    lines.append("---\n")

    for r in results:
        emoji = LIGHT_EMOJI[r.light]
        label = LIGHT_LABEL[r.light]
        lines.append(
            f"**{emoji} {r.criterion}**：{label}  \n"
            f"摘要：{r.summary}  \n"
            f"分析：{r.details}  \n"
            f"法規：{r.law_ref}  \n"
        )

    lines.append("\n---")
    lines.append("📌 **侷限聲明**：本資料庫不含非專利文獻（論文、商業產品說明書）及18個月早期公開空窗期內之未公開先申請案，可能低估風險。")
    return "\n".join(lines)
