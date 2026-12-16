"""Build the provider-backed adapters from settings (part of the composition root)."""

import httpx
from pydantic import SecretStr

from adapters.cached_embedder import CachedEmbedder
from adapters.fakes.embedder import FakeEmbedder
from adapters.fakes.llm import ScriptedLLM
from adapters.fakes.ocr import FakeOCR
from adapters.fallback_ocr import FallbackOCR
from adapters.no_rerank import NoRerank
from adapters.providers.cerebras import CerebrasLLM
from adapters.providers.chat_completions import ChatCompletionsLLM, is_local
from adapters.providers.cloudflare import CloudflareEmbedder, CloudflareReranker
from adapters.providers.deepseek import DeepSeekChat, DeepSeekLLM, DeepSeekOCR, TokenEstimate
from adapters.providers.http import ProviderHttp
from adapters.providers.pricing import TokenPrice
from adapters.providers.usage import Caps, UsageMeter
from adapters.system_clock import SystemClock
from adapters.tesseract_ocr import TesseractOCR
from app.config import Settings
from ports.clock import Clock
from ports.embedder import Embedder
from ports.llm_client import LLMClient, ToolLLMClient
from ports.reranker import Reranker
from ports.vision_ocr import VisionOCR

# What the app says when it runs without a provider, so that the whole path can be tried.
OFFLINE_REPLY = (
    "Đây là câu trả lời mẫu của bản chạy offline (mô hình giả), không phải nội dung luật. "
    "Đặt CLAUSECHECK_GENERATOR_PROVIDER=deepseek trong .env để nhận câu trả lời thật."
)


def _secret(value: SecretStr | None, name: str) -> str:
    if value is None or not value.get_secret_value():
        raise ValueError(f"CLAUSECHECK_{name.upper()} is required")
    return value.get_secret_value()


def _http(settings: Settings, token: str) -> ProviderHttp:
    client = httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"}, timeout=settings.provider_timeout_s
    )
    return ProviderHttp(client)


def _cloudflare(settings: Settings, base_url: str) -> tuple[ProviderHttp, str]:
    account = _secret(settings.cloudflare_account_id, "cloudflare_account_id")
    token = _secret(settings.cloudflare_api_token, "cloudflare_api_token")
    return _http(settings, token), base_url.replace("{account_id}", account)


def build_reranker(settings: Settings, meter: UsageMeter) -> Reranker:
    if settings.reranker_provider == "none":
        return NoRerank()
    http, base_url = _cloudflare(settings, settings.reranker_base_url)
    return CloudflareReranker(
        http,
        meter,
        base_url=base_url,
        model_id=settings.reranker_model,
        neurons_per_mtok=settings.reranker_neurons_per_mtok,
        usd_per_mtok=settings.reranker_usd_per_mtok,
    )


def build_embedder(settings: Settings, meter: UsageMeter) -> Embedder:
    if settings.embedder_provider == "fake":
        return FakeEmbedder(dim=settings.embedder_dim)
    http, base_url = _cloudflare(settings, settings.embedder_base_url)
    remote = CloudflareEmbedder(
        http,
        meter,
        base_url=base_url,
        model_id=settings.embedder_model,
        dim=settings.embedder_dim,
        neurons_per_mtok=settings.embedder_neurons_per_mtok,
        usd_per_mtok=settings.embedder_usd_per_mtok,
    )
    if settings.embedding_cache_dir is None:
        return remote
    return CachedEmbedder(remote, settings.embedding_cache_dir)


def judge_price(settings: Settings) -> TokenPrice:
    return TokenPrice(
        input=settings.judge_usd_per_mtok_input, output=settings.judge_usd_per_mtok_output
    )


def build_judge_llm(
    settings: Settings, *, retry_inside: bool = True
) -> tuple[LLMClient, UsageMeter]:
    """The judge's model, with its own cap and ledger.

    `retry_inside=False` leaves 429 and passing faults to a caller that paces the whole run.
    """
    if settings.judge_provider == "openai_compatible":
        return _chat_completions_judge(settings)
    caps = Caps(settings.max_judge_usd, settings.max_judge_usd, settings.max_daily_neurons)
    meter = UsageMeter(SystemClock(), caps, settings.judge_ledger_file)
    token = _secret(settings.cerebras_api_key, "cerebras_api_key")
    client = httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"}, timeout=settings.provider_timeout_s
    )
    llm = CerebrasLLM(
        # Longer backoff than other providers: the limit is per minute (15, 30, 60 s).
        ProviderHttp(client, max_retries=3 if retry_inside else 0, backoff_s=15),
        meter,
        base_url=settings.judge_base_url,
        model_id=settings.judge_model,
        price=judge_price(settings),
        max_output_tokens=settings.judge_max_output_tokens,
        min_interval_s=settings.judge_min_interval_s,
        json_output=True,
    )
    return llm, meter


def _chat_completions_judge(settings: Settings) -> tuple[LLMClient, UsageMeter]:
    """No price is known for such an endpoint, so its meter stays at zero and has no ledger."""
    caps = Caps(settings.max_judge_usd, settings.max_judge_usd, settings.max_daily_neurons)
    key = settings.judge_api_key.get_secret_value() if settings.judge_api_key else ""
    client = httpx.AsyncClient(
        headers={"Authorization": f"Bearer {key}"} if key else {},
        timeout=settings.judge_timeout_s,
        # A proxy from the environment must not sit between us and a local endpoint.
        trust_env=not is_local(settings.judge_base_url),
    )
    llm = ChatCompletionsLLM(
        # No retry here: the judge run decides when to try again.
        ProviderHttp(client, max_retries=0),
        base_url=settings.judge_base_url,
        model_id=settings.judge_model,
    )
    return llm, UsageMeter(SystemClock(), caps, None)


def deepseek_price(settings: Settings) -> TokenPrice:
    return TokenPrice(
        input=settings.deepseek_input_usd_per_mtok,
        output=settings.deepseek_output_usd_per_mtok,
        peak_multiplier=settings.deepseek_peak_multiplier,
        cache_hit_input=settings.deepseek_cache_hit_usd_per_mtok,
    )


def _deepseek(
    settings: Settings, meter: UsageMeter, clock: Clock, base_url: str, model: str
) -> DeepSeekChat:
    return DeepSeekChat(
        _http(settings, _secret(settings.deepseek_api_key, "deepseek_api_key")),
        meter,
        clock,
        base_url=base_url,
        model_id=model,
        price=deepseek_price(settings),
        max_output_tokens=settings.generator_max_output_tokens,
        estimate=TokenEstimate(
            settings.llm_chars_per_token,
            settings.llm_output_chars_per_token,
            settings.llm_reasoning_token_factor,
        ),
        tool_step_reasoning=(
            None if settings.tool_step_reasoning == "default" else settings.tool_step_reasoning
        ),
        answer_reasoning=(
            None if settings.reasoning_answer == "default" else settings.reasoning_answer
        ),
    )


def build_llm(settings: Settings, meter: UsageMeter, clock: Clock) -> ToolLLMClient:
    if settings.generator_provider == "fake":
        return ScriptedLLM(replies=[], fallback=OFFLINE_REPLY)
    chat = _deepseek(settings, meter, clock, settings.generator_base_url, settings.generator_model)
    return DeepSeekLLM(chat)


def build_primary_ocr(settings: Settings, meter: UsageMeter, clock: Clock) -> VisionOCR:
    """The configured OCR without a fallback, so a benchmark sees its real failures."""
    if settings.ocr_provider == "fake":
        return FakeOCR()
    if settings.ocr_provider == "tesseract":
        return TesseractOCR()
    chat = _deepseek(settings, meter, clock, settings.ocr_base_url, settings.ocr_model)
    return DeepSeekOCR(chat)


def build_ocr(settings: Settings, meter: UsageMeter, clock: Clock) -> VisionOCR:
    primary = build_primary_ocr(settings, meter, clock)
    if settings.ocr_provider == "deepseek":
        return FallbackOCR(primary, TesseractOCR())
    return primary
