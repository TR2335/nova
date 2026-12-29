# 2026-12-18
"""FAISS 向量存储：只存向量与 chunk_id，不存正文。

用 IndexFlatIP（暴力内积/余弦），数据量小时精确且零调参。
大数据量可换 IndexIVFFlat / HNSW，接口不变。

重建说明：2026-12-18 整理目录时原文件被兼容层覆盖，依据 pyc 反汇编的
接口签名与测试期望重建，功能等价。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import faiss
import numpy as np
# scikit-learn is imported lazily inside TfidfEmbedder.fit so the
# production FAISS path does not depend on it.

from ..logging_config import get_logger

logger = get_logger(__name__)


class TfidfEmbedder:
    """本地 TF-IDF 向量生成器：文本 -> 归一化稠密向量。

    注意：这是词法向量，语义能力弱于神经网络 embedding，
    但它零依赖外部服务，适合把 FAISS 链路先跑通。
    """

    def __init__(self, max_features: int = 512) -> None:
        self.max_features = max_features
        self._vec: TfidfVectorizer | None = None

    def fit(self, corpus: Sequence[str]) -> "TfidfEmbedder":
        # 中文按单字切分 + 英文按词切分：analyzer=char 让"批量下单回单"能命中"批量下单、电子回单"
        from sklearn.feature_extraction.text import TfidfVectorizer

        self._vec = TfidfVectorizer(
            max_features=self.max_features,
            analyzer="char",
            token_pattern=None,
        )
        self._vec.fit(list(corpus))
        return self

    @property
    def dim(self) -> int:
        if self._vec is None:
            raise RuntimeError("embedder not fitted")
        return len(self._vec.get_feature_names_out())

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        if self._vec is None:
            raise RuntimeError("embedder not fitted")
        mat = self._vec.transform(list(texts)).toarray().astype("float32")
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return mat / norms


class FaissVectorStore:
    """FAISS 向量存储：只存向量与 chunk_id，不存正文。"""

    def __init__(self, dim: int) -> None:
        self.dim = dim
        self._index = faiss.IndexFlatIP(dim)
        self._ids: List[str] = []

    def add(self, chunk_ids: Sequence[str], vectors: np.ndarray) -> int:
        arr = np.asarray(vectors, dtype="float32")
        if arr.ndim != 2 or arr.shape[1] != self.dim:
            raise ValueError(f"dimension mismatch: expected {self.dim}, got {arr.shape}")
        if len(chunk_ids) != arr.shape[0]:
            raise ValueError("chunk_ids length mismatch")
        self._index.add(arr)
        self._ids.extend(list(chunk_ids))
        return len(chunk_ids)

    def _rebuild_after_removal(self) -> None:
        # IndexFlatIP 不支持直接删除，保留接口供扩展
        pass

    def search(self, query_vec: np.ndarray, top_k: int = 5) -> List[Tuple[str, float]]:
        if self._index.ntotal == 0:
            return []
        arr = np.asarray(query_vec, dtype="float32")
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if arr.shape[1] != self.dim:
            raise ValueError(f"dimension mismatch: expected {self.dim}, got {arr.shape[1]}")
        scores, idxs = self._index.search(arr, top_k)
        out: List[Tuple[str, float]] = []
        for score, idx in zip(scores[0], idxs[0]):
            if idx < 0 or idx >= len(self._ids):
                continue
            out.append((self._ids[idx], float(score)))
        return out

    @property
    def size(self) -> int:
        return self._index.ntotal

    def save(self, directory: str) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self._index, str(d / "vectors.faiss"))
        meta = {"dim": self.dim, "ids": self._ids}
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, directory: str) -> "FaissVectorStore":
        d = Path(directory)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        store = cls(int(meta["dim"]))
        store._index = faiss.read_index(str(d / "vectors.faiss"))
        store._ids = list(meta["ids"])
        return store


def build_from_chunks(chunks: Sequence[Dict[str, object]]) -> Tuple[FaissVectorStore, TfidfEmbedder]:
    """便捷入口：从片段清单（含 content + chunk_id）构建 FAISS 索引。"""
    texts = [str(c.get("content", "")) for c in chunks]
    ids = [str(c.get("chunk_id", "")) for c in chunks]
    embedder = TfidfEmbedder().fit(texts)
    store = FaissVectorStore(embedder.dim)
    store.add(ids, embedder.embed(texts))
    return store, embedder
