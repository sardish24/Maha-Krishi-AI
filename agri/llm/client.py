"""LLM access: Ollama chat model (LangChain) and an availability check.

Same stack as the TA template (LangChain + Ollama); the model name and URL
come from configs/settings.yaml or .env.
"""
from __future__ import annotations

from typing import Any

import requests

from .. import config


class LLMUnavailable(RuntimeError):
    pass


def ollama_available() -> bool:
    settings = config.settings()["llm"]
    try:
        response = requests.get(f"{settings['base_url']}/api/tags", timeout=3)
        names = {m["name"] for m in response.json().get("models", [])}
        return response.ok and (settings["model"] in names or f"{settings['model']}:latest" in names)
    except (requests.RequestException, ValueError):
        return False


def chat_model(json_mode: bool = False, num_ctx: int | None = None):
    """LangChain ChatOllama configured from settings; raises LLMUnavailable if Ollama is not running.
    num_ctx overrides the context window (the query agent needs more room for tool results)."""
    settings = config.settings()["llm"]
    if not ollama_available():
        raise LLMUnavailable(f"Ollama is not reachable at {settings['base_url']} with model "
                             f"'{settings['model']}'. Start it with: ollama serve  (and: ollama pull {settings['model']})")
    from langchain_ollama import ChatOllama

    kwargs: dict[str, Any] = {"format": "json"} if json_mode else {}
    return ChatOllama(model=settings["model"], base_url=settings["base_url"],
                      temperature=settings["temperature"], num_ctx=num_ctx or settings.get("num_ctx", 4096),
                      client_kwargs={"timeout": settings["timeout_seconds"]}, **kwargs)


def model_name() -> str:
    return config.settings()["llm"]["model"]
