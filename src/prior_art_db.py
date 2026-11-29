# -*- coding: utf-8 -*-
"""
前案模擬資料庫（示範用）
說明：因無 TIPO 公報原始語料，此模組使用 TF-IDF 關鍵字相似度
      搭配預建的示範前案資料，模擬「雙塔語意檢索」的操作介面。
      未來可換成真實 BERT-Siamese 模型與 TIPO 公報語料。
"""

from __future__ import annotations
import math
import re
from dataclasses import dataclass
from typing import List, Tuple

# ── 示範前案資料庫 ─────────────────────────────────────────────
# 格式：案號、IPC/LOC 分類、名稱、技術摘要
DEMO_PRIOR_ART = [
    {
        "id": "TW202412345",
        "ipc": "G06F 16/33",
        "name": "一種基於自然語言處理之文件檢索系統",
        "abstract": "本發明提供一種文件檢索系統，包含一向量化模組、一相似度計算模組及一排序模組，透過BERT模型將查詢語句轉換為語意向量，計算與文件資料庫中各文件之餘弦相似度，並回傳相似度最高之文件列表。",
        "keywords": ["自然語言處理", "文件檢索", "語意向量", "BERT", "餘弦相似度", "NLP"],
    },
    {
        "id": "TW202398765",
        "ipc": "G06F 40/56",
        "name": "一種法律文件自動校對裝置及方法",
        "abstract": "本發明關於一種法律文件校對裝置，包含一規則引擎模組及一提示生成模組，能自動偵測法律文書中之格式錯誤、用語不一致及段落缺漏，並生成對應之修正建議。",
        "keywords": ["法律文件", "自動校對", "規則引擎", "格式偵測", "提示生成"],
    },
    {
        "id": "TW202367890",
        "ipc": "G06F 40/30",
        "name": "一種專利說明書輔助撰寫系統",
        "abstract": "本發明提供一種專利說明書撰寫輔助系統，包含模板載入模組、即時偵錯模組及前案推薦模組，幫助使用者依照法定格式撰寫專利申請文件，並提供類似前案供參考。",
        "keywords": ["專利說明書", "撰寫輔助", "模板", "即時偵錯", "前案推薦"],
    },
    {
        "id": "TW202345678",
        "ipc": "H04L 67/10",
        "name": "一種具資料加密功能之本地端推論系統",
        "abstract": "本發明關於一種本地端AI推論系統，不需連接外部雲端伺服器，透過輕量化模型在使用者裝置上進行推論，確保輸入資料不外洩，並包含資料加密儲存機制。",
        "keywords": ["本地端推論", "資料加密", "隱私保護", "輕量模型", "離線AI"],
    },
    {
        "id": "TW202334567",
        "ipc": "G06N 20/00",
        "name": "一種人機協作之智慧財產分析平台",
        "abstract": "本發明提供一種人機協作平台，整合機器學習分類模型與人工審查機制，對智慧財產相關文件進行自動分類與風險評估，並以視覺化介面呈現評估結果供人工決策使用。",
        "keywords": ["人機協作", "智慧財產", "機器學習", "風險評估", "視覺化"],
    },
    {
        "id": "TW202323456",
        "ipc": "G06F 16/903",
        "name": "一種分散式知識圖譜建構方法",
        "abstract": "本發明提供一種知識圖譜建構方法，透過實體抽取、關係識別及圖譜儲存三個階段，將非結構化文本轉換為結構化知識圖譜，並支援語意查詢與推理。",
        "keywords": ["知識圖譜", "實體抽取", "關係識別", "語意查詢", "知識推理"],
    },
    {
        "id": "TW202312345",
        "ipc": "B25J 9/16",
        "name": "一種可折疊式機械手臂結構",
        "abstract": "本新型提供一種可折疊式機械手臂，包含至少兩個關節模組及一驅動模組，各關節模組透過快拆連接件相互連接，可快速折疊以利收納，並透過驅動模組控制各關節之旋轉角度。",
        "keywords": ["機械手臂", "可折疊", "關節模組", "快拆", "驅動模組"],
    },
    {
        "id": "TW202301234",
        "ipc": "A47C 7/14",
        "name": "一種具腰部支撐結構之椅背裝置",
        "abstract": "本新型提供一種椅背裝置，包含一主框架、一腰部支撐板及一調整機構，腰部支撐板可相對主框架上下滑動調整位置，以適應不同使用者之腰部高度需求。",
        "keywords": ["椅背", "腰部支撐", "調整機構", "人體工學", "座椅"],
    },
]

# ── TF-IDF 工具 ───────────────────────────────────────────────

def _tokenize(text: str) -> List[str]:
    """簡易中文分詞：以標點符號切分並回傳兩字以上字串"""
    tokens = re.split(r'[\s，。、；：「」【】（）\(\)\[\],.;:!?！？\n]', text)
    result = []
    for t in tokens:
        t = t.strip()
        if len(t) >= 2:
            result.append(t)
            # 也加入2字元子串（模擬bigram）
            for i in range(len(t) - 1):
                result.append(t[i:i+2])
    return result

def _tf(tokens: List[str]) -> dict:
    freq: dict = {}
    for t in tokens:
        freq[t] = freq.get(t, 0) + 1
    total = len(tokens) or 1
    return {k: v / total for k, v in freq.items()}

def _cosine_sim(vec_a: dict, vec_b: dict) -> float:
    keys = set(vec_a) & set(vec_b)
    if not keys:
        return 0.0
    dot = sum(vec_a[k] * vec_b[k] for k in keys)
    mag_a = math.sqrt(sum(v**2 for v in vec_a.values()))
    mag_b = math.sqrt(sum(v**2 for v in vec_b.values()))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)

def _doc_vector(patent: dict) -> dict:
    text = patent["name"] + " " + patent["abstract"] + " " + " ".join(patent["keywords"])
    return _tf(_tokenize(text))

# 預先建立向量快取
_DOC_VECTORS = [_doc_vector(p) for p in DEMO_PRIOR_ART]


# ── 公開介面 ──────────────────────────────────────────────────

def search_prior_art(query: str, top_k: int = 3) -> List[dict]:
    """
    輸入草稿文字，回傳 Top-K 相似前案。
    每筆結果包含：id, ipc, name, abstract, similarity（0~1）
    """
    if not query or len(query.strip()) < 5:
        return []

    q_vec = _tf(_tokenize(query))
    scores: List[Tuple[float, int]] = []
    for i, doc_vec in enumerate(_DOC_VECTORS):
        sim = _cosine_sim(q_vec, doc_vec)
        scores.append((sim, i))

    scores.sort(key=lambda x: x[0], reverse=True)
    results = []
    for sim, idx in scores[:top_k]:
        p = DEMO_PRIOR_ART[idx].copy()
        p["similarity"] = round(sim, 3)
        results.append(p)
    return results


def format_prior_art_md(results: List[dict]) -> str:
    """將前案搜尋結果格式化為 Markdown"""
    if not results:
        return "（草稿內容不足，無法進行前案比對，請輸入更多技術描述。）"

    lines = ["### 🔍 相似前案（示範資料庫）\n"]
    lines.append("> ⚠️ 本結果來自**示範資料庫**，非真實 TIPO 公報。實際申請前請至[智慧局專利檢索系統](https://twpat.tipo.gov.tw/)進行完整檢索。\n")
    for i, r in enumerate(results, 1):
        bar = "█" * int(r["similarity"] * 10) + "░" * (10 - int(r["similarity"] * 10))
        lines.append(
            f"**[{i}] {r['id']}**  \n"
            f"- 名稱：{r['name']}  \n"
            f"- 分類號：`{r['ipc']}`  \n"
            f"- 相似度：`{r['similarity']:.2f}` {bar}  \n"
            f"- 技術摘要：{r['abstract'][:80]}…  \n"
        )
    return "\n".join(lines)
