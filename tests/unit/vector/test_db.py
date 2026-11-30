"""Unit tests for VectorDB writes against a real (temporary) LanceDB table."""
from __future__ import annotations

import pytest

pytest.importorskip("lancedb")

from mcp_logseq.vector.db import VectorDB
from mcp_logseq.vector.types import LogseqChunk

DIMS = 3


def _chunk(chunk_id: str, text: str = "hello") -> LogseqChunk:
    page, _, index = chunk_id.rpartition("::")
    return LogseqChunk(
        id=chunk_id, page=page, text=text, raw=text, tags=[], date=None,
        properties="{}", block_index=int(index), vector=[0.1, 0.2, 0.3],
    )


def _ids(db: VectorDB) -> list[str]:
    return sorted(db._table.to_arrow().column("id").to_pylist())


def test_upsert_replaces_existing_chunk(tmp_path):
    db = VectorDB.open(str(tmp_path), DIMS)
    db.upsert([_chunk("AI/ollama::0", "old")])
    db.upsert([_chunk("AI/ollama::0", "new")])
    rows = db._table.to_arrow().to_pylist()
    assert [(r["id"], r["text"]) for r in rows] == [("AI/ollama::0", "new")]


def test_delete_by_ids_removes_chunks(tmp_path):
    db = VectorDB.open(str(tmp_path), DIMS)
    db.upsert([_chunk("AI::0"), _chunk("AI::1"), _chunk("2026_11_25::0")])
    db.delete_by_ids(["AI::0", "2026_11_25::0"])
    assert _ids(db) == ["AI::1"]


def test_ids_with_quotes_are_escaped(tmp_path):
    db = VectorDB.open(str(tmp_path), DIMS)
    db.upsert([_chunk("Bob's page::0", "old"), _chunk('say "hi"::0')])
    db.upsert([_chunk("Bob's page::0", "new")])
    db.delete_by_ids(['say "hi"::0'])
    rows = db._table.to_arrow().to_pylist()
    assert [(r["id"], r["text"]) for r in rows] == [("Bob's page::0", "new")]
