"""Model providers. Pick one with 'gemini:<model>' or 'ollama:<model>'."""

from __future__ import annotations

from collections.abc import Callable

from proofpatch.models.base import Model, ModelError
from proofpatch.models.gemini import GeminiModel
from proofpatch.models.ollama import OllamaModel

DEFAULT_MODEL = "gemini:gemini-3.5-flash-lite"


def build_model(
    spec: str,
    gemini_key: str | None = None,
    on_wait: Callable[[float, str], None] | None = None,
    requests_per_minute: float | None = None,
) -> Model:
    provider, _, name = spec.partition(":")
    if not name:
        raise ModelError(f"write the model as provider:name, for example {DEFAULT_MODEL}")
    if provider == "gemini":
        if not gemini_key:
            raise ModelError(
                "GEMINI_API_KEY is not set. Create a free key at https://aistudio.google.com/apikey"
            )
        return GeminiModel(name, gemini_key, on_wait, requests_per_minute or 10)
    if provider == "ollama":
        return OllamaModel(name, on_wait=on_wait)
    raise ModelError(f"unknown provider '{provider}'. Use gemini or ollama")


__all__ = ["DEFAULT_MODEL", "GeminiModel", "Model", "ModelError", "OllamaModel", "build_model"]
