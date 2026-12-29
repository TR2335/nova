"""Unit tests for FaissIndexManager (no PG/Redis/embedding service)."""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

pytest.importorskip("faiss")
pytest.importorskip("numpy")

from rag_service.services.faiss_index_manager import FaissIndexManager  # noqa: E402


def make_settings(**overrides):
    base = dict(
        faiss_enabled=True,
        faiss_overfetch=4,
        faiss_max_projects=2,
        faiss_rebuild_ttl_seconds=300,
        faiss_max_chunks_per_project=100,
        embedding_dimensions=3,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def test_build_and_search_ordering():
    project_id = uuid4()
    rows = [("a", [1.0, 0.0, 0.0]), ("b", [0.0, 1.0, 0.0]), ("c", [0.9, 0.1, 0.0])]

    async def loader(pid, limit):
        assert pid == project_id
        return rows[:limit]

    manager = FaissIndexManager(settings=make_settings(), loader=loader)
    hits = run(manager.search(project_id, [1.0, 0.0, 0.0], 2))
    assert [h[0] for h in hits] == ["a", "c"]
    assert hits[0][1] >= hits[1][1]


def test_disabled_returns_none_and_never_loads():
    called = []

    async def loader(pid, limit):
        called.append(pid)
        return [("a", [1.0, 0.0, 0.0])]

    manager = FaissIndexManager(
        settings=make_settings(faiss_enabled=False), loader=loader
    )
    assert run(manager.search(uuid4(), [1.0, 0.0, 0.0], 5)) is None
    assert called == []


def test_invalidate_rebuild_sees_new_data():
    project_id = uuid4()
    state = {"rows": [("old", [1.0, 0.0, 0.0])]}

    async def loader(pid, limit):
        return state["rows"][:limit]

    manager = FaissIndexManager(settings=make_settings(), loader=loader)
    assert run(manager.search(project_id, [1.0, 0.0, 0.0], 5))[0][0] == "old"
    state["rows"] = [("new", [1.0, 0.0, 0.0])]
    # Without invalidate the cached index still serves old data.
    assert run(manager.search(project_id, [1.0, 0.0, 0.0], 5))[0][0] == "old"
    manager.invalidate(project_id)
    assert run(manager.search(project_id, [1.0, 0.0, 0.0], 5))[0][0] == "new"


def test_dimension_mismatch_falls_back():
    async def loader(pid, limit):
        return [("a", [1.0, 0.0, 0.0])]

    manager = FaissIndexManager(settings=make_settings(), loader=loader)
    assert run(manager.search(uuid4(), [1.0, 0.0], 5)) is None


def test_loader_failure_falls_back():
    async def loader(pid, limit):
        raise RuntimeError("pg down")

    manager = FaissIndexManager(settings=make_settings(), loader=loader)
    assert run(manager.search(uuid4(), [1.0, 0.0, 0.0], 5)) is None


def test_oversized_project_falls_back():
    async def loader(pid, limit):
        return [(str(i), [1.0, 0.0, 0.0]) for i in range(limit)]

    manager = FaissIndexManager(
        settings=make_settings(faiss_max_chunks_per_project=2), loader=loader
    )
    assert run(manager.search(uuid4(), [1.0, 0.0, 0.0], 5)) is None


def test_lru_eviction():
    async def loader(pid, limit):
        return [("a", [1.0, 0.0, 0.0])]

    manager = FaissIndexManager(
        settings=make_settings(faiss_max_projects=2), loader=loader
    )
    projects = [uuid4() for _ in range(3)]
    for pid in projects:
        assert run(manager.search(pid, [1.0, 0.0, 0.0], 1)) is not None
    assert len(manager._indexes) == 2
    assert str(projects[0]) not in manager._indexes
