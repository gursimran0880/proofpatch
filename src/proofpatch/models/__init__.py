"""Model providers. Pick one with 'groq:<model>' or 'ollama:<model>'."""

from __future__ import annotations

from collections.abc import Callable

from proofpatch.models.base import Model, ModelError
from proofpatch.models.groq import GroqModel
from proofpatch.models.ollama import OllamaModel

DEFAULT_MODEL = "groq:openai/gpt-oss-120b"


def build_model(
    spec: str,
    groq_key: str | None = None,
    on_wait: Callable[[float, str], None] | None = None,
) -> Model:
    provider, _, name = spec.partition(":")
    if not name:
        raise ModelError(f"write the model as provider:name, for example {DEFAULT_MODEL}")
    if provider == "groq":
        if not groq_key:
            raise ModelError(
                "GROQ_API_KEY is not set. Create a free key at https://console.groq.com/keys"
            )
        return GroqModel(name, groq_key, on_wait)
    if provider == "ollama":
        return OllamaModel(name, on_wait=on_wait)
    raise ModelError(f"unknown provider '{provider}'. Use groq or ollama")


__all__ = ["DEFAULT_MODEL", "GroqModel", "Model", "ModelError", "OllamaModel", "build_model"]
