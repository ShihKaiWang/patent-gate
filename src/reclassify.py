# -*- coding: utf-8 -*-
"""
改請建議引擎
交叉比對「所選專利種類」與「草稿實質內容」，
提示使用者是否應改請其他類型或考慮一案兩請。
"""

import re
from dataclasses import dataclass
from typing import List

@dataclass
class ReclassifyAdvice:
    triggered: bool
    level: str           # "error" | "warning" | "info"
    message: str
    reason: str
    law_ref: str
    suggestion: str


# ── 關鍵字集 ──────────────────────────────────────────────────

METHOD_KEYWORDS = [
    "方法", "步驟", "流程", "程序", "製程", "製造方法", "操作方法",
    "配方", "算法", "演算法", "演算", "執行步驟", "處理步驟",
    "S1", "S2", "S3",  # 流程圖步驟命名慣例
]

SOFTWARE_KEYWORDS = [
    "程式碼", "軟體", "應用程式", "app", "APP", "函式", "函數",
    "演算法", "模型訓練", "神經網路", "深度學習", "機器學習",
]

APPEARANCE_KEYWORDS = [
    "外觀", "造形", "視覺", "色彩", "花紋", "圖案", "介面設計",
    "GUI", "圖形化使用者介面", "電腦圖像", "圖示", "圖標",
    "美觀", "外型", "外形",
]

STRUCTURE_KEYWORDS = [
    "形狀", "構造", "組合", "本體", "外殼", "框架", "支架",
    "連接件", "固定件", "結構體",
]

# 法定排除標的（新型不得包含）
NEW_MODEL_EXCLUDED = ["方法", "步驟", "流程", "配方", "演算法", "軟體", "程式"]


# ── 主分析函式 ────────────────────────────────────────────────

def analyze_reclassify(patent_type: str, text: str) -> List[ReclassifyAdvice]:
    """
    分析草稿內容，回傳改請建議清單。
    patent_type: "invention" | "new_model" | "design"
    """
    advices: List[ReclassifyAdvice] = []
    text_lower = text  # 保留原文大小寫（已是中文為主）

    has_method    = any(kw in text for kw in METHOD_KEYWORDS)
    has_software  = any(kw in text for kw in SOFTWARE_KEYWORDS)
    has_appearance = any(kw in text for kw in APPEARANCE_KEYWORDS)
    has_structure = any(kw in text for kw in STRUCTURE_KEYWORDS)

    # 偵測請求項是否只有方法項
    claim_text = _extract_claims_text(text)
    claim_has_method = any(kw in claim_text for kw in ["方法", "步驟", "流程"]) if claim_text else False
    claim_only_appearance = (
        has_appearance and
        not any(kw in claim_text for kw in METHOD_KEYWORDS + STRUCTURE_KEYWORDS)
    ) if claim_text else False

    # ── 規則 1：新型包含方法/步驟 → 建議改請發明 ─────────────
    if patent_type == "new_model":
        found_excluded = [kw for kw in NEW_MODEL_EXCLUDED if kw in text]
        if found_excluded:
            advices.append(ReclassifyAdvice(
                triggered=True,
                level="error",
                message="⚠️ 新型專利草稿中含有「方法/步驟/軟體」等非物品構造內容",
                reason=f"偵測到關鍵字：{'、'.join(found_excluded[:5])}。新型專利僅保護物品之形狀、構造或組合，不得包含方法、步驟、流程或純軟體演算法。",
                law_ref="專利法第104條（新型定義）",
                suggestion="建議將申請類型改為【發明專利】。若同時有物品結構創新，可考慮同日提出「一案兩請」（新型+發明），請參閱專利法第32條。",
            ))

    # ── 規則 2：發明草稿只著重外觀/GUI → 建議改請設計 ─────────
    if patent_type == "invention":
        if claim_only_appearance and not has_method and not has_structure:
            advices.append(ReclassifyAdvice(
                triggered=True,
                level="warning",
                message="💡 草稿內容著重視覺外觀或 GUI，可考慮改請設計專利",
                reason=f"偵測到外觀相關關鍵字（{', '.join([kw for kw in APPEARANCE_KEYWORDS if kw in text][:3])}），且未見明顯技術手段描述。",
                law_ref="專利法第121條（設計定義）",
                suggestion="若創新重點在於物品視覺外觀（形狀、花紋、色彩）或電腦圖像/GUI，建議改請【設計專利】，保護期15年且較易取得。",
            ))

    # ── 規則 3：發明草稿包含物品結構 → 提示考慮一案兩請 ────────
    if patent_type == "invention" and has_structure and not has_method:
        advices.append(ReclassifyAdvice(
            triggered=True,
            level="info",
            message="💡 草稿含實體結構描述，可評估是否同時申請新型（一案兩請）",
            reason="偵測到物品形狀/構造描述，如此發明也可用新型快速取得保護。",
            law_ref="專利法第32條（一案兩請）",
            suggestion="可在同一申請日同時提出發明與新型申請（一案兩請）：新型快速取得保護，發明取得後新型自動消滅。須注意新型取得後行使權利需先取得技術報告（第115條）。",
        ))

    # ── 規則 4：設計包含大量技術構造描述 → 建議改請發明/新型 ───
    if patent_type == "design":
        structure_count = sum(1 for kw in STRUCTURE_KEYWORDS if kw in text)
        if structure_count >= 3:
            advices.append(ReclassifyAdvice(
                triggered=True,
                level="warning",
                message="⚠️ 設計專利草稿含大量構造/機械描述，可能不符設計保護範圍",
                reason=f"偵測到 {structure_count} 個結構相關關鍵字（{', '.join([kw for kw in STRUCTURE_KEYWORDS if kw in text][:4])}）。設計專利保護視覺外觀，不保護內部構造或機械功能。",
                law_ref="專利法第121條（設計定義）、第126條（揭露要求）",
                suggestion="若創新重點在內部結構或機械功能，請改請【發明專利】或【新型專利】。設計說明書應聚焦於外觀視覺特徵。",
            ))

    # ── 規則 5：草稿含純軟體/演算法 → 提示注意可專利性 ─────────
    if patent_type in ("invention", "new_model") and has_software:
        advices.append(ReclassifyAdvice(
            triggered=True,
            level="warning",
            message="💡 草稿含軟體/演算法描述，請確認請求項撰寫符合技術性要求",
            reason="純軟體或商業方法本身可能不具可專利性，需結合具體技術手段撰寫。",
            law_ref="專利法第24條（不予發明專利之標的）、審查基準第二篇第十二章（電腦軟體相關發明）",
            suggestion="軟體相關發明請求項應以「一種系統/裝置，包含…處理器，執行…步驟以實現…功效」之結構撰寫，避免以純演算法形式呈現。",
        ))

    return advices


def _extract_claims_text(text: str) -> str:
    """擷取所有請求項文字"""
    matches = re.findall(r'【請求項\d+】(.*?)(?=【請求項|\Z)', text, re.DOTALL)
    return " ".join(matches)


def format_reclassify_md(advices: List[ReclassifyAdvice]) -> str:
    if not advices:
        return "✅ 未偵測到明顯改請需求，專利類型選擇與草稿內容相符。"

    lines = ["### 🔄 專利類型診斷\n"]
    for a in advices:
        lines.append(
            f"**{a.message}**  \n"
            f"- 原因：{a.reason}  \n"
            f"- 法規依據：{a.law_ref}  \n"
            f"- 建議：{a.suggestion}  \n"
        )
    return "\n".join(lines)
