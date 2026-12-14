# -*- coding: utf-8 -*-
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

print("Step 1: import")
from sentence_transformers import SentenceTransformer
from vector_store import VectorStore, STORE_PATH
print("OK")

print("Step 2: load model (CPU)")
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2", device="cpu")
print("OK")

print("Step 3: encode")
vec = model.encode(["附屬項引用格式"], show_progress_bar=False)
print("OK shape:", vec.shape)

print("Step 4: load vector store, exists:", VectorStore.exists(STORE_PATH))
if VectorStore.exists(STORE_PATH):
    store = VectorStore.load(STORE_PATH)
    print("OK count:", store.count())

    print("Step 5: query")
    results = store.query(vec[0].tolist(), n_results=2)
    print("OK docs:", len(results["documents"][0]))
    for doc in results["documents"][0]:
        print(" -", doc[:80])
else:
    print("向量庫不存在，請先執行 build_db.py")

print("\n=== ALL PASSED ===")
