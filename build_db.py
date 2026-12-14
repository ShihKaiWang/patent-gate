# -*- coding: utf-8 -*-
"""
build_db.py — 一次性建構向量資料庫
執行方式：python build_db.py
約需 5~15 分鐘（視 PDF 大小與 CPU/GPU 速度）
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from pdf_parser import parse_all_pdfs

# ── 設定 ──────────────────────────────────────────────────────

DATA_DIR   = r"d:\AI法律"                        # PDF 所在資料夾
DB_DIR     = os.path.join(os.path.dirname(__file__), "chroma_db")  # 向量庫儲存位置
COLLECTION = "patent_law"                         # 集合名稱
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"  # 多語言嵌入模型（支援中文）
BATCH_SIZE = 64                                   # 每批嵌入數量

# ── 主流程 ────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("專利任意門 — 向量資料庫建構工具")
    print("=" * 60)

    # 1. 解析 PDF
    print("\n📄 步驟1：解析 PDF 文件")
    chunks = parse_all_pdfs(DATA_DIR)
    if not chunks:
        print("❌ 未找到任何 PDF，請確認 DATA_DIR 路徑正確")
        return

    # 2. 載入嵌入模型
    print(f"\n🤖 步驟2：載入嵌入模型 {MODEL_NAME}")
    print("  （首次執行會下載模型，約 400MB，請稍候...）")
    model = SentenceTransformer(MODEL_NAME)
    print("  ✅ 模型載入完成")

    # 3. 初始化 ChromaDB
    print(f"\n🗃️  步驟3：初始化向量資料庫（{DB_DIR}）")
    os.makedirs(DB_DIR, exist_ok=True)
    client = chromadb.PersistentClient(path=DB_DIR)

    # 若已存在則刪除重建
    existing = [c.name for c in client.list_collections()]
    if COLLECTION in existing:
        print(f"  ⚠️  已存在集合 '{COLLECTION}'，刪除後重建...")
        client.delete_collection(COLLECTION)

    collection = client.create_collection(
        name=COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )
    print("  ✅ 集合建立完成")

    # 4. 批次嵌入並寫入
    print(f"\n⚡ 步驟4：嵌入 {len(chunks)} 塊文字並寫入資料庫")
    total = len(chunks)
    for start in range(0, total, BATCH_SIZE):
        batch   = chunks[start:start + BATCH_SIZE]
        texts   = [c.text for c in batch]
        ids     = [c.chunk_id for c in batch]
        metas   = [{"source": c.source, "page": c.page, "section": c.section} for c in batch]

        embeddings = model.encode(texts, show_progress_bar=False).tolist()

        collection.add(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metas,
        )

        done = min(start + BATCH_SIZE, total)
        pct  = done / total * 100
        bar  = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        print(f"  [{bar}] {done}/{total} ({pct:.0f}%)", end="\r", flush=True)

    print(f"\n  ✅ 寫入完成，共 {collection.count()} 筆")

    # 5. 快速驗證
    print("\n🔍 步驟5：快速驗證查詢")
    test_q   = "新型專利的申請要件"
    test_emb = model.encode([test_q]).tolist()
    results  = collection.query(query_embeddings=test_emb, n_results=3)

    print(f"  查詢：「{test_q}」")
    for i, (doc, meta) in enumerate(zip(results["documents"][0], results["metadatas"][0]), 1):
        print(f"  [{i}] {meta['source']} p.{meta['page']} — {doc[:60]}...")

    print("\n" + "=" * 60)
    print("✅ 向量資料庫建構完成！")
    print(f"   位置：{DB_DIR}")
    print("   下一步：執行 python app.py 啟動應用程式")
    print("=" * 60)


if __name__ == "__main__":
    main()
