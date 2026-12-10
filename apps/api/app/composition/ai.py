"""Retrieval, the search agent and the answer pipeline."""

from dataclasses import dataclass

from adapters.bm25 import BM25Index, syllables
from adapters.fakes.sparse_index import InMemorySparseIndex
from agent.agentic import AgenticSearch, PromptExtras, SearchStrategy
from agent.amendments import PendingAmendments, load_pending
from agent.answer import AnswerPipeline
from agent.calc.tools import build_calc_tools
from agent.graph import SearchLimits
from agent.persona import PERSONA_DAM, with_addenda
from agent.planned_search import PlannedSearch
from agent.planner import Planner, PlannerSettings
from agent.prompts import SYSTEM_PROMPT
from agent.rewrite import QueryRewriter
from agent.tools import GetArticleTool, SearchLawTool, Tool
from app.config import Settings
from ports.clock import Clock
from ports.llm_client import ToolLLMClient
from ports.reranker import Reranker
from ports.sparse_index import SparseIndex
from retrieval.catalog import ChunkCatalog, load_refs
from retrieval.hybrid import HybridRetriever, SparseRetriever
from retrieval.rerank import RerankingRetriever
from retrieval.search import DenseRetriever, Retriever


def build_sparse_index(settings: Settings) -> SparseIndex:
    if settings.retrieval_mode == "dense":
        return InMemorySparseIndex()
    if settings.sparse_tokenizer == "syllable":
        return BM25Index(syllables)
    # Imported here on purpose: pyvi is not installed in the production image.
    from adapters.pyvi_words import words

    return BM25Index(words)


def _retriever(
    settings: Settings,
    dense: DenseRetriever,
    index: SparseIndex,
    catalog: ChunkCatalog,
    reranker: Reranker,
) -> Retriever:
    if settings.reranker_provider != "none":
        if settings.retrieval_mode != "dense":
            raise ValueError("the reranker is only wired to dense retrieval")
        return RerankingRetriever(dense, reranker, candidates=settings.rerank_candidates)
    if settings.retrieval_mode == "dense":
        return dense
    sparse = SparseRetriever(index, catalog, law_id=settings.law_id)
    if settings.retrieval_mode == "sparse":
        return sparse
    return HybridRetriever(
        dense, sparse, candidates=settings.hybrid_candidates, rrf_k=settings.rrf_k
    )


def build_agent(
    settings: Settings, llm: ToolLLMClient, dense: Retriever, catalog: ChunkCatalog
) -> SearchStrategy | None:
    """Also used by the eval, to build prompt variants over one container's adapters."""
    if settings.calc_tools and not (settings.agentic or settings.planner):
        raise ValueError("calc_tools needs agentic search or the planner, which offer the tools")
    if settings.planner_supplement and not (settings.planner and settings.agentic):
        raise ValueError("planner_supplement needs both planner and agentic")
    if settings.offtopic_skip and (settings.planner or not settings.agentic):
        raise ValueError("offtopic_skip needs agentic search without the planner")
    if settings.followup_context and (settings.planner or not settings.agentic):
        raise ValueError("followup_context needs agentic search without the planner")
    if not (settings.agentic or settings.planner):
        return None
    plain = settings.retrieval_mode == "dense" and settings.reranker_provider == "none"
    if not plain or settings.rewrite_mode != "off":
        raise ValueError("agentic search only runs on plain dense retrieval, without rewriting")
    search = SearchLawTool(dense, top_k=settings.agent_search_top_k)
    article = GetArticleTool(
        catalog,
        load_refs(settings.articles_file),
        law_id=settings.law_id,
        max_refs=settings.agent_max_refs,
    )
    tools: dict[str, Tool] = {search.spec.name: search, article.spec.name: article}
    if settings.calc_tools:
        tools.update(build_calc_tools(article.article))
    limits = SearchLimits(
        max_tool_calls=settings.agent_max_tool_calls,
        max_calc_calls=settings.agent_max_calc_calls,
        max_planner_tokens=settings.agent_max_planner_tokens,
        max_seconds=settings.agent_max_seconds,
        preview_chars=settings.agent_preview_chars,
    )
    loop = (
        AgenticSearch(
            llm,
            tools,
            dense,
            fallback_top_k=settings.top_k,
            limits=limits,
            prompt_version=settings.agent_prompt_version,
            with_calc=settings.calc_tools,
            extras=PromptExtras(
                PERSONA_DAM if settings.persona_dam else None,
                settings.offtopic_skip,
                settings.followup_context,
            ),
        )
        if settings.agentic
        else None
    )
    if not settings.planner:
        return loop
    planner = Planner(
        llm,
        PlannerSettings(
            law_ids=(settings.law_id,),
            max_queries=settings.planner_max_queries,
            history_messages=settings.planner_history_messages,
            history_chars=settings.planner_history_chars,
        ),
    )
    return PlannedSearch(
        planner,
        tools,
        dense,
        law_ids=frozenset({settings.law_id}),
        max_queries=settings.planner_max_queries,
        fallback_top_k=settings.top_k,
        supplement=loop if settings.planner_supplement else None,
    )


@dataclass(frozen=True)
class RetrievalParts:
    dense: DenseRetriever
    sparse_index: SparseIndex
    catalog: ChunkCatalog
    reranker: Reranker


def build_pipeline(
    settings: Settings, llm: ToolLLMClient, parts: RetrievalParts, clock: Clock
) -> AnswerPipeline:
    amendments = None
    if settings.pending_amendments:
        amendments = PendingAmendments(load_pending(settings.pending_amendments_file), clock)
    rewriter = None
    if settings.rewrite_mode != "off":
        rewriter = QueryRewriter(llm, settings.rewrite_mode, settings.rewrite_cache_dir)
    return AnswerPipeline(
        _retriever(settings, parts.dense, parts.sparse_index, parts.catalog, parts.reranker),
        llm,
        top_k=settings.top_k,
        rewriter=rewriter,
        agent=build_agent(settings, llm, parts.dense, parts.catalog),
        amendments=amendments,
        stream=settings.streaming,
        system_prompt=with_addenda(SYSTEM_PROMPT, PERSONA_DAM)
        if settings.persona_dam
        else SYSTEM_PROMPT,
    )
