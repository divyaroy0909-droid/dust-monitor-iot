"""One place that builds the Groq chat model. Returns None without a key."""
from __future__ import annotations

import logging

from . import config

log = logging.getLogger("ai.llm")


def get_llm(temperature: float = 0.2, max_tokens: int = 400, reasoning_effort: str = "low"):
    """gpt-oss is a reasoning model: its thinking counts inside max_tokens.
    'low' keeps it fast and leaves room for the actual answer."""
    if not config.GROQ_API_KEY:
        return None
    try:
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=config.GROQ_MODEL,
            api_key=config.GROQ_API_KEY,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
        )
    except Exception as exc:  # bad model id, missing package
        log.warning("Groq model unavailable: %s", exc)
        return None


def text_of(message) -> str:
    """LangChain message -> plain string, whatever the content shape is."""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text", ""))
        return "".join(parts).strip()
    return str(content).strip()
