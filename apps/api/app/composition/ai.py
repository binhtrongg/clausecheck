"""Retrieval, the search agent and the answer pipeline."""

from collections.abc import Mapping, Sequence

from agent.agentic import AgenticSearch, PromptExtras, SearchStrategy
from agent.amendments import PendingAmendments, load_pending
from agent.answer import AnswerPipeline
from agent.article_links import ArticleLinks
from agent.calc.tools import build_calc_tools
from agent.graph import References, SearchLimits
from agent.persona import ASSUMPTIONS_ADDENDUM, PERSONA_DAM, with_addenda
from agent.planned_search import PlannedSearch
from agent.planner import Planner, PlannerSettings
from agent.prompts import SYSTEM_PROMPT
from agent.rewrite import QueryRewriter
from agent.tools import GetArticleTool, ReadArticlesTool, SearchLawTool, Tool
from agent.tuning import AgentTuning
from agent.xref import CrossReferences
from app.composition.llm_steps import StepModels
from app.composition.retrieval import RetrievalParts, build_retriever
from app.config import Settings
from ports.clock import Clock
from ports.llm_client import ToolLLMClient
from retrieval.catalog import ChunkCatalog, load_refs
from retrieval.search import Retriever
from retrieval.xref import reference_graph


def _check_agent_flags(settings: Settings) -> None:
    if settings.calc_tools and not (settings.agentic or settings.planner):
        raise ValueError("calc_tools needs agentic search or the planner, which offer the tools")
    if settings.planner_supplement and not (settings.planner and settings.agentic):
        raise ValueError("planner_supplement needs both planner and agentic")
    if settings.dedupe_resent_articles and settings.xref_expand:
        # What the planner is charged for fetched articles assumes they are sent in full.
        raise ValueError("dedupe_resent_articles does not go with xref_expand")
    if settings.xref_expand and settings.xref_agentic:
        raise ValueError("xref_expand and xref_agentic are two ways to do one thing: choose one")
    loop_only = (
        "offtopic_skip",
        "followup_context",
        "xref_expand",
        "xref_agentic",
        "calc_assumptions",
        "reserve_calc_round",
        "user_article_hint",
        "dedupe_resent_articles",
        "parallel_tools",
        "calc_schema_on_demand",
        "stable_tool_list",
        "planner_round_cap_3",
        "planner_round_cap_2",
    )
    for flag in loop_only:
        if getattr(settings, flag) and (settings.planner or not settings.agentic):
            raise ValueError(f"{flag} needs agentic search without the planner")
    if settings.planner_architecture != "default" and (settings.planner or not settings.agentic):
        raise ValueError("planner_architecture needs agentic search without the planner")
    if not (settings.agentic or settings.planner):
        return
    if settings.retrieval_mode != "dense" or settings.rewrite_mode != "off":
        raise ValueError("agentic search runs on dense or hybrid retrieval, without rewriting")


def _tuning(settings: Settings, models: StepModels) -> AgentTuning:
    return AgentTuning(
        dedupe_resent_articles=settings.dedupe_resent_articles,
        parallel_tools=settings.parallel_tools,
        calc_schema_on_demand=settings.calc_schema_on_demand,
        stable_tool_list=settings.stable_tool_list,
        plan_once=settings.planner_architecture == "plan_once",
        max_tool_rounds=settings.max_planner_rounds,
        later_rounds_llm=models.planner_later,
        calc_llm=models.calc_fallback,
        tolerate_truncated_calc=settings.calc_fallback_max_output_tokens is not None,
    )


def _tool_loop(
    settings: Settings,
    models: StepModels,
    dense: Retriever,
    tools: dict[str, Tool],
    references: References,
) -> AgenticSearch:
    limits = SearchLimits(
        max_tool_calls=settings.max_search_calls,
        max_calc_calls=settings.agent_max_calc_calls,
        max_read_calls=settings.agent_max_article_reads,
        max_planner_tokens=settings.agent_max_planner_tokens,
        max_seconds=settings.agent_max_seconds,
        preview_chars=settings.agent_preview_chars,
        chars_per_token=settings.llm_chars_per_token,
    )
    return AgenticSearch(
        models.planner_round1,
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
            settings.user_article_hint,
        ),
        references=references,
        limit_notice=settings.limit_notice,
        reserve_calc_round=settings.reserve_calc_round,
        tuning=_tuning(settings, models),
    )


def _references(
    settings: Settings,
    refs: Mapping[int, Sequence[int]],
    article: GetArticleTool,
    catalog: ChunkCatalog,
) -> References:
    xref = None
    if settings.xref_expand:
        xref = CrossReferences(
            reference_graph(refs),
            article.article,
            max_per_call=settings.xref_max_per_call,
            max_chars=settings.xref_max_chars,
        )
    links = None
    if settings.xref_agentic:
        titles = {
            c.article_no: c.article_title for c in catalog.chunks if c.law_id == settings.law_id
        }
        links = ArticleLinks(reference_graph(refs), titles, max_links=settings.xref_max_links)
    return References(xref, links)


def build_agent(
    settings: Settings,
    llm: ToolLLMClient,
    dense: Retriever,
    catalog: ChunkCatalog,
    models: StepModels | None = None,
) -> SearchStrategy | None:
    """Also used by the eval, to build prompt variants over one container's adapters."""
    models = models or StepModels.shared(llm)
    _check_agent_flags(settings)
    if not (settings.agentic or settings.planner):
        return None
    search = SearchLawTool(dense, top_k=settings.agent_search_top_k)
    refs = load_refs(settings.articles_file)
    article = GetArticleTool(
        catalog, refs, law_id=settings.law_id, max_refs=settings.agent_max_refs
    )
    tools: dict[str, Tool] = {search.spec.name: search, article.spec.name: article}
    if settings.calc_tools:
        tools.update(build_calc_tools(article.article, assumptions=settings.calc_assumptions))
    references = _references(settings, refs, article, catalog)
    if references.links is not None:
        read = ReadArticlesTool(article.article)
        tools[read.spec.name] = read
    loop = _tool_loop(settings, models, dense, tools, references) if settings.agentic else None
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


def _answer_prompt(settings: Settings) -> str:
    addenda = [PERSONA_DAM] if settings.persona_dam else []
    if settings.calc_tools and settings.calc_assumptions:
        addenda.append(ASSUMPTIONS_ADDENDUM)
    return with_addenda(SYSTEM_PROMPT, *addenda)


def build_pipeline(
    settings: Settings,
    llm: ToolLLMClient,
    parts: RetrievalParts,
    clock: Clock,
    models: StepModels | None = None,
) -> AnswerPipeline:
    models = models or StepModels.shared(llm)
    amendments = None
    if settings.pending_amendments:
        amendments = PendingAmendments(load_pending(settings.pending_amendments_file), clock)
    rewriter = None
    if settings.rewrite_mode != "off":
        rewriter = QueryRewriter(llm, settings.rewrite_mode, settings.rewrite_cache_dir)
    retriever = build_retriever(settings, parts)
    return AnswerPipeline(
        retriever,
        models.answer,
        top_k=settings.top_k,
        rewriter=rewriter,
        agent=build_agent(settings, llm, retriever, parts.catalog, models),
        amendments=amendments,
        stream=settings.streaming,
        system_prompt=_answer_prompt(settings),
        flag_unverified=settings.flag_unverified,
    )
