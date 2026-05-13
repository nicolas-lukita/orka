import httpx
import asyncio
import logging
import json
from typing import AsyncGenerator

from app.config import settings

logger = logging.getLogger(__name__)


def _format_ollama_request_failure(exc: BaseException, model: str, op: str) -> str:
    """httpx timeouts often have an empty str(exc); include URL, base, model, and timeout settings."""
    parts = [f"{type(exc).__name__}", str(exc).strip() or "(no message from library)"]
    if isinstance(exc, httpx.TimeoutException):
        req = getattr(exc, "request", None)
        if req is not None:
            parts.append(f"url={req.url!s}")
    parts.extend([
        f"ollama_base={settings.OLLAMA_BASE_URL!r}",
        f"model={model!r}",
        f"read_timeout_s={settings.LLM_REQUEST_TIMEOUT}",
        f"op={op}",
    ])
    return " | ".join(parts)


class OllamaClient:
    """Uses a fresh AsyncClient per request so LLM_REQUEST_TIMEOUT always matches current settings."""

    @staticmethod
    def _http_timeout() -> httpx.Timeout:
        return httpx.Timeout(
            connect=10.0,
            read=float(settings.LLM_REQUEST_TIMEOUT),
            write=10.0,
            pool=10.0,
        )

    async def close(self) -> None:
        """No pooled client; kept for app lifespan compatibility."""
        return None

    async def chat(
        self,
        model: str,
        messages: list[dict],
        tools: list[dict] | None = None,
        stream: bool = False,
    ) -> dict | AsyncGenerator[dict, None]:
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools

        if stream:
            return self._chat_stream(payload)

        async with httpx.AsyncClient(
            base_url=settings.OLLAMA_BASE_URL,
            timeout=self._http_timeout(),
        ) as client:
            for attempt in range(3):
                try:
                    resp = await client.post("/api/chat", json=payload)
                    resp.raise_for_status()
                    return resp.json()
                except httpx.TimeoutException as e:
                    detail = _format_ollama_request_failure(e, model, "chat")
                    raise RuntimeError(
                        f"Ollama chat timed out. {detail}. "
                        "Set LLM_REQUEST_TIMEOUT and AGENT_TIMEOUT_SECONDS in .env (agent must be "
                        "greater than read timeout). Restart the backend after changing .env.",
                    ) from e
                except (httpx.HTTPStatusError, httpx.ConnectError) as e:
                    detail = _format_ollama_request_failure(e, model, "chat")
                    logger.warning("Ollama chat attempt %d failed: %s", attempt + 1, detail)
                    if attempt == 2:
                        raise RuntimeError(
                            f"Ollama chat failed after 3 attempts. {detail}.",
                        ) from e
                    await asyncio.sleep(1.0 * (attempt + 1))

    async def _chat_stream(self, payload: dict) -> AsyncGenerator[dict, None]:
        async with httpx.AsyncClient(
            base_url=settings.OLLAMA_BASE_URL,
            timeout=self._http_timeout(),
        ) as client:
            async with client.stream("POST", "/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if line.strip():
                        yield json.loads(line)

    async def embed(self, text: str | list[str], model: str | None = None) -> list:
        model = model or settings.EMBEDDING_MODEL
        payload = {"model": model}
        if isinstance(text, list):
            payload["input"] = text
        else:
            payload["input"] = [text]

        async with httpx.AsyncClient(
            base_url=settings.OLLAMA_BASE_URL,
            timeout=self._http_timeout(),
        ) as client:
            for attempt in range(3):
                try:
                    resp = await client.post("/api/embed", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    return data.get("embeddings", [])
                except httpx.TimeoutException as e:
                    detail = _format_ollama_request_failure(e, model, "embed")
                    raise RuntimeError(
                        f"Ollama embed timed out. {detail}.",
                    ) from e
                except (httpx.HTTPStatusError, httpx.ConnectError) as e:
                    detail = _format_ollama_request_failure(e, model, "embed")
                    logger.warning("Ollama embed attempt %d failed: %s", attempt + 1, detail)
                    if attempt == 2:
                        raise RuntimeError(
                            f"Ollama embed failed after 3 attempts. {detail}",
                        ) from e
                    await asyncio.sleep(1.0 * (attempt + 1))

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(
                base_url=settings.OLLAMA_BASE_URL,
                timeout=httpx.Timeout(10.0),
            ) as client:
                resp = await client.get("/")
                return resp.status_code == 200
        except Exception:
            return False


ollama_client = OllamaClient()
