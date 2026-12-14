# -*- coding: utf-8 -*-
"""
build_db.py — 建構向量資料庫（純 numpy，無 ChromaDB 依賴）
執行方式：python build_db.py
約需 5~10 分鐘
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from sentence_transformers import SentenceTransformer
from pdf_parser  import parse_all_pdfs
from vector_store import VectorStore, STORE_PATH

DATA_DIR   = r"d:\AI法律"
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
BATCH_SIZE = 64

def main():
    print("=" * 60)
    print("專利任意門 — 向量資料庫建構工具 v2")
    print("=" * 60)

    print("\n📄 步驟1：解析 PDF 文件")
    chunks = parse_all_pdfs(DATA_DIR)
    if not chunks:
        print("❌ 未找到任何 PDF")
        return

    print(f"\n🤖 步驟2：載入嵌入模型（強制 CPU）")
    model = SentenceTransformer(MODEL_NAME, device="cpu")
    print("  ✅ 模型載入完成")

    print(f"\n⚡ 步驟3：嵌入 {len(chunks)} 塊並寫入向量庫")
    store = VectorStore()
    total = len(chunks)

    for start in range(0, total, BATCH_SIZE):
        batch      = chunks[start:start + BATCH_SIZE]
        texts      = [c.text for c in batch]
        ids        = [c.chunk_id for c in batch]
        metas      = [{"source": c.source, "page": c.page, "section": c.section} for c in batch]
        embeddings = model.encode(texts, show_progress_bar=False).tolist()
        store.add(ids=ids, documents=texts, embeddings=embeddings, metadatas=metas)

        done = min(start + BATCH_SIZE, total)
        pct  = done / total * 100
        bar  = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        print(f"  [{bar}] {done}/{total} ({pct:.0f}%)", end="\r", flush=True)

    print(f"\n  ✅ 嵌入完成，共 {store.count()} 筆")

    print(f"\n💾 步驟4：儲存至 {STORE_PATH}")
    store.save()

    print("\n🔍 步驟5：快速驗證")
    test_q   = "新型專利的申請要件"
    test_emb = model.encode([test_q], show_progress_bar=False).tolist()
    results  = store.query(test_emb[0], n_results=3)
    print(f"  查詢：「{test_q}」")
    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        print(f"  → {meta['source']} p.{meta['page']}：{doc[:60]}…")

    print("\n" + "=" * 60)
    print("✅ 完成！執行 python app.py 啟動應用程式")
    print("=" * 60)

if __name__ == "__main__":
    main()
