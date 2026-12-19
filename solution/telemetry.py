"""Telemetry helpers: real wall-clock latency, provider token counts, and transparent cost."""
import time
from typing import Any

from .config import EngineConfig


class Timer:
    """Simple monotonic timer returning milliseconds."""

    def __init__(self) -> None:
        self._start = time.perf_counter()

    def elapsed_ms(self) -> float:
        return round((time.perf_counter() - self._start) * 1000.0, 2)


def compute_cost_usd(
    input_tokens: int,
    output_tokens: int,
    config: EngineConfig,
) -> float:
    """Calculate USD cost strictly from real token counts and configured pricing.

    Returns 0.0 when token counts are zero (e.g., local fallback or failed API call)
    or when pricing is not configured for the model. Never fabricates values.
    """
    if input_tokens <= 0 and output_tokens <= 0:
        return 0.0
    if config.input_price_per_1m is None or config.output_price_per_1m is None:
        return 0.0
    in_cost = (max(0, input_tokens) / 1_000_000.0) * config.input_price_per_1m
    out_cost = (max(0, output_tokens) / 1_000_000.0) * config.output_price_per_1m
    return round(in_cost + out_cost, 6)


def extract_gemini_usage(response: Any) -> tuple[int, int]:
    """Read real prompt/candidate token counts from a google-genai response."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return 0, 0
    in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
    return in_tok, out_tok


def build_telemetry(
    latency_ms: float,
    input_tokens: int,
    output_tokens: int,
    model: str,
    config: EngineConfig,
) -> dict[str, Any]:
    return {
        "latency_ms": round(float(latency_ms), 2),
        "input_tokens": max(0, int(input_tokens)),
        "output_tokens": max(0, int(output_tokens)),
        "cost_usd": compute_cost_usd(input_tokens, output_tokens, config),
        "model": str(model or "none"),
    }
