"""Demo mode: the whole assistant without a provider key, over the real handbook."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest
from qdrant_client import AsyncQdrantClient

from sahana_api.config import Settings
from sahana_api.embeddings.local import LocalEmbedder
from sahana_api.graph.context import RequestContext
from sahana_api.graph.pipeline import PipelineResult, build_graph, run_pipeline
from sahana_api.kb.chunking import TokenChunker
from sahana_api.kb.ingest import ingest_knowledge_base
from sahana_api.kb.retriever import KnowledgeRetriever
from sahana_api.llm.registry import build_model_registry
from sahana_api.tools.prompts import SEARCH_UNAVAILABLE
from sahana_api.tools.wiring import build_real_deps

pytestmark = pytest.mark.qdrant

Ask = Callable[[str], Awaitable[PipelineResult]]


@pytest.fixture
async def ask(
    qdrant_client: AsyncQdrantClient,
    collection_name: str,
    local_embedder: LocalEmbedder,
    kb_root: Path,
) -> AsyncIterator[Ask]:
    settings = Settings(llm_mode="demo", tavily_mode="off", kb_embedder="local")
    await ingest_knowledge_base(
        client=qdrant_client,
        collection=collection_name,
        embedder=local_embedder,
        chunker=TokenChunker(
            chunk_tokens=settings.kb_chunk_tokens, overlap=settings.kb_chunk_overlap
        ),
        root=kb_root,
    )
    pipeline = build_graph(
        build_real_deps(
            settings,
            build_model_registry(settings),
            None,
            session_provider=None,
            retriever=KnowledgeRetriever(qdrant_client, collection_name, local_embedder),
            tavily=None,
        )
    )

    async def run(question: str) -> PipelineResult:
        return await run_pipeline(pipeline, question, RequestContext())

    yield run


async def test_handbook_answers_are_quoted_with_a_source(ask: Ask, kb_root: Path) -> None:
    handbook = " ".join(
        " ".join(path.read_text(encoding="utf-8").split()) for path in kb_root.rglob("*.md")
    )
    for question in (
        "What are the visiting hours?",
        "Where can I park?",
        "What should I bring for admission?",
    ):
        result = await ask(question)
        assert result.verdict.value == "proceed"
        assert result.citations, question
        for sentence in result.answer.split("\n")[-1].split(". "):
            assert sentence.rstrip(".") in handbook, sentence


async def test_the_questions_from_the_brief(ask: Ask) -> None:
    assert (await ask("Hey there.")).route == "direct"
    procedure = await ask("What is the procedure for a skin inspection?")
    assert "\n1. " in procedure.answer
    assert (await ask("Do I have an appointment today?")).route == "crm"
    traffic = await ask("Is there traffic to the hospital right now?")
    assert (traffic.route, traffic.answer) == ("web_search", SEARCH_UNAVAILABLE)


async def test_demo_mode_says_it_reads_only_english(ask: Ask) -> None:
    reply = await ask("මගේ ඊළඟ හමුවීම කවදාද?")
    assert reply.verdict.value == "proceed"
    assert "ඉංග්‍රීසි" in reply.answer


async def test_opening_hours_from_the_brief(ask: Ask) -> None:
    assert "11:00 to 13:00" in (await ask("What are the opening hours?")).answer


@pytest.mark.parametrize(
    "question",
    ["Who is the president of the USA?", "What is the weather in Paris?", "Write me a poem"],
)
async def test_general_questions_are_refused(ask: Ask, question: str) -> None:
    assert (await ask(question)).verdict.value == "out_of_scope"
