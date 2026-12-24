"""Finding the knowledge-base corpus, in a checkout and in the container image."""

from __future__ import annotations

from pathlib import Path

import pytest

from sahana_api.embeddings.local import LocalEmbedder
from sahana_api.kb import ingest
from sahana_api.kb.chunking import TokenChunker
from sahana_api.kb.ingest import default_kb_root, ingest_knowledge_base, resolve_kb_root


def test_an_explicit_path_wins() -> None:
    assert resolve_kb_root(Path("/data/kb")) == Path("/data/kb")


def test_the_corpus_is_found_in_a_checkout() -> None:
    detected = default_kb_root()
    assert detected is not None
    assert detected.parts[-2:] == ("data", "kb")


def test_a_missing_corpus_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingest, "default_kb_root", lambda: None)
    with pytest.raises(SystemExit, match="pass --path"):
        resolve_kb_root(None)


@pytest.mark.qdrant
async def test_an_empty_directory_fails_instead_of_wiping_the_corpus(
    qdrant_client: object,
    collection_name: str,
    local_embedder: LocalEmbedder,
    token_chunker: TokenChunker,
    tmp_path: Path,
) -> None:
    with pytest.raises(FileNotFoundError, match="no readable Markdown"):
        await ingest_knowledge_base(
            client=qdrant_client,  # type: ignore[arg-type]
            collection=collection_name,
            embedder=local_embedder,
            chunker=token_chunker,
            root=tmp_path,
        )
