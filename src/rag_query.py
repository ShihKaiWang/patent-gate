# -*- coding: utf-8 -*-
"""
RAG 查詢模組
流程：使用者問題 → 向量搜尋相關法條 → 組成 Prompt → Ollama LLM 回答
"""

import os
from typing import List, Dict, Tuple
import chromadb
from sentence_transformers import SentenceTransformer

# ── 設定 ──────────────────────────────────────────────────────

DB_DIR     = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
COLLECTION = "patent_law"
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
TOP_K      = 5       # 每次查詢取回幾塊參考文件
LLM_MODEL  = "qwen2.5:7b"   # Ollama 模型名稱

# 系統提示詞
SYSTEM_PROMPT = """你是「專利任意門」的法規助理，專門協助台灣專利申請人了解《專利法》、《專利法施行細則》與智慧局審查基準。

回答規則：
1. 只根據下方提供的「參考法條/審查基準」內容回答，不可憑空捏造法律規定
2. 回答後必須標註引用來源（文件名稱與頁碼）
3. 若參考資料不足以回答，直接說「目前資料庫中找不到相關規定，建議查閱智慧局官網或諮詢專利師」
4. 語氣親切但精確，避免使用過於艱澀的法律術語，必要時附上白話說明
5. 不提供「一定會核准」等確定性保證
6. 回答結尾視情況提醒使用者：複雜個案建議諮詢合格專利師"""

# ── 單例快取 ──────────────────────────────────────────────────
_model      = None
_collection = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def _get_collection():
    global _collection
    if _collection is None:
        client = chromadb.PersistentClient(path=os.path.abspath(DB_DIR))
        _collection = client.get_collection(COLLECTION)
    return _collection


def is_db_ready() -> bool:
    """檢查向量資料庫是否已建構"""
    db_path = os.path.abspath(DB_DIR)
    return os.path.exists(db_path) and os.path.exists(os.path.join(db_path, "chroma.sqlite3"))


# ── 核心查詢函式 ──────────────────────────────────────────────

def retrieve(query: str, top_k: int = TOP_K) -> List[Dict]:
    """語意搜尋，回傳相關文件片段清單"""
    model      = _get_model()
    collection = _get_collection()

    emb     = model.encode([query]).tolist()
    results = collection.query(query_embeddings=emb, n_results=top_k)

    docs = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        docs.append({
            "text":     doc,
            "source":   meta.get("source", ""),
            "page":     meta.get("page", 0),
            "section":  meta.get("section", ""),
            "distance": round(dist, 4),
        })
    return docs


def build_prompt(query: str, docs: List[Dict]) -> str:
    """把檢索到的文件組成 Prompt"""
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
    """呼叫 Ollama LLM，回傳回答文字"""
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
                "❌ 無法連接 Ollama 服務。\n\n"
                "請確認：\n"
                "1. 已安裝 Ollama：https://ollama.com/download\n"
                "2. 已下載模型：在終端機執行 `ollama pull qwen2.5:7b`\n"
                "3. Ollama 正在執行（系統匣有 Ollama 圖示）"
            )
        return f"❌ LLM 錯誤：{err}"


def query_rag(question: str) -> Tuple[str, str]:
    """
    完整 RAG 流程
    回傳：(LLM回答, 參考來源摘要)
    """
    if not is_db_ready():
        return (
            "⚠️ 向量資料庫尚未建構。\n請先執行：`python build_db.py`",
            ""
        )

    # 1. 語意檢索
    docs = retrieve(question)

    # 2. 組 Prompt
    prompt = build_prompt(question, docs)

    # 3. LLM 回答
    answer = ask_llm(prompt)

    # 4. 整理來源
    sources = []
    for d in docs:
        label = f"📄 {d['source']} p.{d['page']}"
        if d["section"]:
            label += f"（{d['section']}）"
        sources.append(label)
    source_md = "\n".join(sources)

    return answer, source_md


def query_rag_no_llm(question: str) -> Tuple[str, str]:
    """
    純檢索模式（不需要 Ollama），直接回傳原文片段
    適合展示或 Ollama 未安裝時的 fallback
    """
    if not is_db_ready():
        return "⚠️ 向量資料庫尚未建構，請先執行 build_db.py", ""

    docs = retrieve(question, top_k=3)
    if not docs:
        return "找不到相關法條，請嘗試換個關鍵字。", ""

    parts = []
    for i, d in enumerate(docs, 1):
        src = f"{d['source']} 第{d['page']}頁"
        if d["section"]:
            src += f"（{d['section']}）"
        parts.append(f"**[{i}] {src}**\n\n{d['text'][:400]}{'...' if len(d['text']) > 400 else ''}")

    answer = "\n\n---\n\n".join(parts)
    sources = [f"📄 {d['source']} p.{d['page']}" for d in docs]
    return answer, "\n".join(sources)
