import json

import httpx
from opentelemetry.trace import SpanKind

from . import config, telemetry

_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def chat(messages: list[dict]) -> str:
    """Devolve o texto gerado."""
    with _call_span("chat", config.CHAT_MODEL) as span:
        telemetry.set_content(span, "gen_ai.input.messages", _semconv(messages))
        response = _client.post("/chat/completions", json={"model": config.CHAT_MODEL, "messages": messages})
        response.raise_for_status()
        body = response.json()
        message, usage = body["choices"][0]["message"], body.get("usage", {})
        cached = usage.get("prompt_tokens_details", {}).get("cached_tokens", 0)
        span.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
        span.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
        span.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
        telemetry.set_content(span, "gen_ai.output.messages", _semconv([message]))
    return message["content"]


def _call_span(operation: str, model: str):
    attributes = {"gen_ai.operation.name": operation, "gen_ai.provider.name": "openai", "gen_ai.request.model": model}
    return telemetry.span(f"{operation} {model}", attributes, SpanKind.CLIENT)


def _semconv(messages: list[dict]) -> str:
    """Mensagens no formato das GenAI semantic conventions."""
    return json.dumps([{"role": m["role"], "parts": [{"type": "text", "content": m["content"]}]} for m in messages],
                      ensure_ascii=False)


def embed_question(question: str) -> list[float]:
    with _call_span("embeddings", config.EMBEDDING_MODEL) as span:
        vectors, usage = embed([question])
        span.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
    return vectors[0]


def embed(texts: list[str]) -> tuple[list[list[float]], dict]:
    """Devolve os vetores e o objeto usage do provider."""
    response = _client.post("/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts})
    response.raise_for_status()
    body = response.json()
    data = sorted(body["data"], key=lambda item: item["index"])
    return [item["embedding"] for item in data], body.get("usage", {})
