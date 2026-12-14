# -*- coding: utf-8 -*-
"""
RAG 查詢模組 — 區塊感知版
依據使用者目前編輯的區塊（【技術領域】【先前技術】等），
從向量資料庫取出對應審查基準法條，直接在撰寫介面顯示。
"""

import os
import threading
from typing import List, Dict, Tuple

# ── 設定 ──────────────────────────────────────────────────────

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
TOP_K      = 4
LLM_MODEL  = "qwen2.5:7b"

# ── 區塊 → 預設查詢關鍵字映射 ────────────────────────────────
# 當偵測到使用者在某個區塊時，自動補入對應的法規關鍵字
BLOCK_QUERIES = {
    "【發明名稱】":    "發明名稱撰寫規範",
    "【新型名稱】":    "新型名稱撰寫規範",
    "【設計名稱】":    "設計名稱物品名稱規範",
    "【技術領域】":    "技術領域撰寫規範審查基準",
    "【先前技術】":    "先前技術引用習知技術缺點",
    "【發明內容】":    "發明內容問題手段功效撰寫",
    "【新型內容】":    "新型內容撰寫規範",
    "【圖式簡單說明】": "圖式簡單說明每幅圖對應",
    "【實施方式】":    "實施方式充分揭露可據以實現",
    "【符號說明】":    "符號說明元件標號對照",
    "【摘要】":       "摘要字數限制250字商業宣傳",
    "【物品用途】":    "設計專利物品用途說明",
    "【設計說明】":    "設計說明不主張色彩虛線",
    "【請求項":       "請求項獨立項附屬項撰寫格式",
}

SYSTEM_PROMPT = """你是「專利任意門」的法規助理，專門協助台灣專利申請人了解《專利法》、《專利法施行細則》與智慧局審查基準。

回答規則：
1. 只根據下方提供的「參考法條/審查基準」內容回答，不可憑空捏造
2. 回答後標註引用來源（文件名稱與頁碼）
3. 若資料不足，說明「目前資料庫找不到相關規定，建議查閱智慧局官網」
4. 語氣親切精確，必要時附白話說明
5. 不提供「一定會核准」等確定性保證"""

# ── 延遲載入單例（避免 Gradio thread 初始化衝突）────────────
_model = None
_store = None
_lock  = threading.Lock()


def _get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer
                _model = SentenceTransformer(MODEL_NAME, device="cpu")
    return _model


def _get_store():
    global _store
    if _store is None:
        with _lock:
            if _store is None:
                from vector_store import VectorStore, STORE_PATH
                _store = VectorStore.load(STORE_PATH)
    return _store


def is_db_ready() -> bool:
    from vector_store import VectorStore, STORE_PATH
    return VectorStore.exists(STORE_PATH)


# ── 偵測游標所在區塊 ──────────────────────────────────────────

def detect_current_block(text: str, cursor_line: int = -1) -> str:
    """
    從草稿文字偵測使用者目前所在的區塊標題。
    cursor_line = -1 時，取最後一個出現的區塊標題。
    """
    lines = text.split("\n")
    if cursor_line == -1:
        cursor_line = len(lines) - 1

    current_block = ""
    for i, line in enumerate(lines):
        if i > cursor_line:
            break
        stripped = line.strip()
        for block_key in BLOCK_QUERIES:
            if stripped.startswith(block_key) or block_key in stripped:
                current_block = block_key
                break
    return current_block


# ── 核心查詢函式 ──────────────────────────────────────────────

def retrieve(query: str, top_k: int = TOP_K) -> List[Dict]:
    """語意搜尋，回傳相關文件片段"""
    model = _get_model()
    store = _get_store()

    emb     = model.encode([query], show_progress_bar=False)
    results = store.query(emb[0].tolist(), n_results=top_k)

    docs = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        docs.append({
            "text":    doc,
            "source":  meta.get("source", ""),
            "page":    meta.get("page", 0),
            "section": meta.get("section", ""),
            "distance": round(float(dist), 4),
        })
    return docs


def build_prompt(query: str, docs: List[Dict]) -> str:
    context_parts = []
    for i, d in enumerate(docs, 1):
        src = f"{d['source']} 第{d['page']}頁"
        if d["section"]:
            src += f"（{d['section']}）"
        context_parts.append(f"【參考資料 {i}】來源：{src}\n{d['text']}")
    context = "\n\n".join(context_parts)
    return (
        f"{SYSTEM_PROMPT}\n\n"
        f"=== 參考法條/審查基準 ===\n{context}\n\n"
        f"=== 使用者問題 ===\n{query}\n\n"
        f"=== 請根據上方參考資料回答 ==="
    )


def ask_llm(prompt: str) -> str:
    try:
        import ollama
        response = ollama.chat(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.1, "num_predict": 1024},
        )
        return response["message"]["content"]
    except Exception as e:
        err = str(e)
        if "connection" in err.lower() or "refused" in err.lower():
            return (
                "❌ 無法連接 Ollama。\n"
                "請確認：\n"
                "1. 已安裝 Ollama：https://ollama.com/download\n"
                "2. 已下載模型：`ollama pull qwen2.5:7b`\n"
                "3. Ollama 正在背景執行"
            )
        return f"❌ LLM 錯誤：{err}"


# ── 區塊感知法條查詢（主要對外介面）─────────────────────────

def query_by_block(text: str, extra_question: str = "") -> Tuple[str, str]:
    """
    偵測草稿中游標所在區塊，查詢對應審查基準，回傳 Markdown。
    extra_question：使用者額外輸入的問題（可空白）
    回傳：(法條說明 Markdown, 來源摘要)
    """
    if not is_db_ready():
        return (
            "⚠️ 向量資料庫未建構，請先執行 `python build_db.py`",
            ""
        )

    # 決定查詢字串
    block = detect_current_block(text)
    if extra_question.strip():
        query = extra_question.strip()
        block_label = f"（自訂問題）"
    elif block:
        query = BLOCK_QUERIES.get(block, block)
        block_label = f"（偵測到區塊：{block}）"
    else:
        query = "專利說明書撰寫基本規範"
        block_label = "（通用規範）"

    docs = retrieve(query, top_k=TOP_K)
    if not docs:
        return "找不到相關法條，請嘗試輸入具體問題。", ""

    # 整理輸出
    parts = [f"### 📌 相關審查基準 {block_label}\n"]
    for i, d in enumerate(docs, 1):
        src = f"{d['source']} 第{d['page']}頁"
        if d["section"]:
            src += f"（{d['section']}）"
        sim = 1 - d["distance"]  # cosine distance → similarity
        parts.append(
            f"**[{i}] {src}** （相關度 {sim:.0%}）\n\n"
            f"{d['text'][:350]}{'…' if len(d['text']) > 350 else ''}\n"
        )

    answer = "\n---\n".join(parts)
    sources = "\n".join([f"📄 {d['source']} p.{d['page']}" for d in docs])
    return answer, sources


def query_rag(question: str) -> Tuple[str, str]:
    """LLM 整合回答（需 Ollama）"""
    if not is_db_ready():
        return "⚠️ 向量資料庫未建構，請先執行 `python build_db.py`", ""
    docs   = retrieve(question)
    prompt = build_prompt(question, docs)
    answer = ask_llm(prompt)
    sources = "\n".join([f"📄 {d['source']} p.{d['page']}" for d in docs])
    return answer, sources


def query_rag_no_llm(question: str) -> Tuple[str, str]:
    """純檢索模式（不需 Ollama）"""
    if not is_db_ready():
        return "⚠️ 向量資料庫未建構，請先執行 `python build_db.py`", ""
    docs = retrieve(question, top_k=3)
    if not docs:
        return "找不到相關法條，請嘗試換個關鍵字。", ""
    parts = []
    for i, d in enumerate(docs, 1):
        src = f"{d['source']} 第{d['page']}頁"
        if d["section"]:
            src += f"（{d['section']}）"
        parts.append(f"**[{i}] {src}**\n\n{d['text'][:400]}{'…' if len(d['text'])>400 else ''}")
    answer  = "\n\n---\n\n".join(parts)
    sources = "\n".join([f"📄 {d['source']} p.{d['page']}" for d in docs])
    return answer, sources
