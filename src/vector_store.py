# -*- coding: utf-8 -*-
"""
純 Python 向量儲存庫（取代 ChromaDB）
使用 numpy 餘弦相似度 + pickle 持久化，零額外依賴、無 C++ 擴充衝突。
"""

import os
import pickle
import numpy as np
from typing import List, Dict, Tuple

STORE_PATH = os.path.join(os.path.dirname(__file__), "..", "vector_store.pkl")


class VectorStore:
    def __init__(self):
        self.texts:      List[str]       = []
        self.embeddings: np.ndarray      = None   # shape (N, dim)
        self.metadatas:  List[Dict]      = []
        self.ids:        List[str]       = []

    def add(self, ids: List[str], documents: List[str],
            embeddings: List[List[float]], metadatas: List[Dict]):
        vecs = np.array(embeddings, dtype=np.float32)
        if self.embeddings is None:
            self.embeddings = vecs
        else:
            self.embeddings = np.vstack([self.embeddings, vecs])
        self.texts.extend(documents)
        self.metadatas.extend(metadatas)
        self.ids.extend(ids)

    def query(self, query_embedding: List[float], n_results: int = 5) -> Dict:
        if self.embeddings is None or len(self.texts) == 0:
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

        q = np.array(query_embedding, dtype=np.float32)
        # 餘弦相似度
        norms = np.linalg.norm(self.embeddings, axis=1)
        q_norm = np.linalg.norm(q)
        if q_norm == 0:
            sims = np.zeros(len(self.texts))
        else:
            sims = self.embeddings @ q / (norms * q_norm + 1e-9)

        top_idx = np.argsort(sims)[::-1][:n_results]
        docs  = [self.texts[i]     for i in top_idx]
        metas = [self.metadatas[i] for i in top_idx]
        dists = [float(1 - sims[i]) for i in top_idx]  # distance = 1 - similarity
        return {"documents": [docs], "metadatas": [metas], "distances": [dists]}

    def count(self) -> int:
        return len(self.texts)

    def save(self, path: str = STORE_PATH):
        with open(path, "wb") as f:
            pickle.dump({
                "texts":      self.texts,
                "embeddings": self.embeddings,
                "metadatas":  self.metadatas,
                "ids":        self.ids,
            }, f)
        print(f"  儲存向量庫：{path}（{self.count()} 筆）")

    @classmethod
    def load(cls, path: str = STORE_PATH) -> "VectorStore":
        with open(path, "rb") as f:
            data = pickle.load(f)
        store = cls()
        store.texts      = data["texts"]
        store.embeddings = data["embeddings"]
        store.metadatas  = data["metadatas"]
        store.ids        = data["ids"]
        return store

    @staticmethod
    def exists(path: str = STORE_PATH) -> bool:
        return os.path.exists(path)
