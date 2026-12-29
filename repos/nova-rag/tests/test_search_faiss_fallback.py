"""FAISS wiring tests for SearchService.semantic_search.

No real PG/Redis/embedding service: embedding, FAISS manager and the
pgvector store are fakes. If optional deps are missing the module is
skipped instead of erroring.
"""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

search_module = pytest.importorskip("rag_service.services.search")
faiss_manager_module = pytest.importorskip(
    "rag_service.services.faiss_index_manager"
)


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


class FakeEmbeddingsClient:
    async def aembed_query(self, query):
        return [1.0, 0.0, 0.0]


class FakeVectorStore:
    def __init__(self):
        self.calls = 0

    async def similarity_search_for_project(self, **kwargs):
        self.calls += 1
        return []


def make_service(monkeypatch, faiss_enabled, manager):
    service = search_module.SearchService.__new__(search_module.SearchService)
    service.settings = SimpleNamespace(
        faiss_enabled=faiss_enabled, faiss_overfetch=4, answer_min_score=0.0
    )
    service.vector_store_service = FakeVectorStore()

    async def fake_embedding_service(project_id):
        return SimpleNamespace(embeddings_client=FakeEmbeddingsClient())

    monkeypatch.setattr(
        search_module, "get_embedding_service_for_project", fake_embedding_service
    )
    async def fake_denied_file_ids(*args, **kwargs):
        return set()

    monkeypatch.setattr(
        search_module, "get_denied_file_ids", fake_denied_file_ids
    )
    monkeypatch.setattr(
        faiss_manager_module, "get_faiss_index_manager", lambda: manager
    )
    return service


def test_disabled_never_touches_faiss(monkeypatch):
    class ExplodingManager:
        async def search(self, *args, **kwargs):
            raise AssertionError("FAISS must not be touched when disabled")

    service = make_service(monkeypatch, False, ExplodingManager())
    response = run(service.semantic_search("hello", uuid4()))
    assert response.results == []
    assert service.vector_store_service.calls == 1


def test_faiss_hits_back_checked_against_pg(monkeypatch):
    project_id = uuid4()
    collection_id = uuid4()
    good_id, deleted_id, other_collection_id = uuid4(), uuid4(), uuid4()

    class FakeManager:
        async def search(self, pid, query_vec, top_k):
            return [
                (str(deleted_id), 0.99),
                (str(other_collection_id), 0.98),
                (str(good_id), 0.97),
            ]

    service = make_service(monkeypatch, True, FakeManager())
    infos = {
        good_id: {
            "file_id": uuid4(),
            "collection_id": collection_id,
            "content": "good chunk",
            "document_title": "Doc",
            "metadata": {},
            "created_at": datetime.now(timezone.utc),
        },
        other_collection_id: {
            "file_id": uuid4(),
            "collection_id": uuid4(),
            "content": "other collection",
            "document_title": "Doc2",
            "metadata": {},
            "created_at": datetime.now(timezone.utc),
        },
    }

    async def fake_info(document_id, pid):
        assert pid == project_id
        return infos.get(document_id)

    service._get_document_info = fake_info
    response = run(
        service.semantic_search("hello", project_id, collection_id=collection_id)
    )
    assert [r.document_id for r in response.results] == [good_id]
    assert response.results[0].metadata.get("faiss") is True
    assert response.search_metadata.search_type == "faiss_semantic"
    assert service.vector_store_service.calls == 0


def test_faiss_exception_falls_back_to_pgvector(monkeypatch):
    class BrokenManager:
        async def search(self, *args, **kwargs):
            raise RuntimeError("faiss exploded")

    service = make_service(monkeypatch, True, BrokenManager())
    response = run(service.semantic_search("hello", uuid4()))
    assert response.results == []
    assert service.vector_store_service.calls == 1
