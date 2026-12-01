"""Model routing layer (doc section 5).

Tasks resolve to LOCAL_MODEL / EMBEDDING_MODEL / CLOUD_MODEL / VISION_MODEL.
Sprint 1: local LLM (user's hosted endpoint, OpenAI-compatible) + embeddings.
Cloud and vision are stubs activated later.
"""
import asyncio
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


class ModelRouter:
    """Resolves a task type to the configured model endpoint."""

    def __init__(self) -> None:
        s = get_settings()
        self._chat = {
            "base_url": s.llm_base_url,
            "api_key": s.llm_api_key,
            "model": s.llm_model,
        }
        self._embedding = {
            "base_url": s.embedding_effective_base_url,
            "api_key": s.embedding_effective_api_key,
            "model": s.embedding_model,
        }

    @property
    def chat_config(self) -> dict:
        return dict(self._chat)

    @property
    def embedding_config(self) -> dict:
        return dict(self._embedding)

    def resolve(self, task: str) -> dict:
        if task in ("embedding", "embed"):
            return self._embedding
        if task in ("vision",):
            raise NotImplementedError("Vision model not configured yet")
        if task in ("cloud",):
            raise NotImplementedError("Cloud fallback not configured yet")
        return self._chat


class LLMError(RuntimeError):
    """Raised when the LLM endpoint fails — surfaced as a structured error card, never silent."""


class LLMClient:
    """Minimal async OpenAI-compatible client (chat completions + embeddings)."""

    # Use the system CA bundle: internally-hosted endpoints (e.g. https://api.ai.oac)
    # may not chain to certifi's bundled roots.
    SYSTEM_CA = "/etc/ssl/certs/ca-certificates.crt"

    def __init__(self, config: dict, timeout: float = 60.0, max_retries: int = 2) -> None:
        self.config = config
        self.timeout = timeout
        self.max_retries = max_retries
        self._verify = self.SYSTEM_CA if Path(self.SYSTEM_CA).exists() else True

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.config['api_key']}",
            "Content-Type": "application/json",
        }

    async def chat(self, messages: list[dict], temperature: float = 0.4) -> str:
        url = f"{self.config['base_url'].rstrip('/')}/chat/completions"
        payload = {"model": self.config["model"], "messages": messages, "temperature": temperature}
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout, verify=self._verify) as client:
                    resp = await client.post(url, json=payload, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]
            except Exception as e:  # noqa: BLE001 — surfaced as LLMError
                last_err = e
                log.warning("llm_chat_retry", attempt=attempt + 1, error=str(e))
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (attempt + 1))
        raise LLMError(f"LLM chat failed after {self.max_retries + 1} attempts: {last_err}") from last_err

    async def embed(self, texts: list[str]) -> list[list[float]]:
        url = f"{self.config['base_url'].rstrip('/')}/embeddings"
        payload = {"model": self.config["model"], "input": texts}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, verify=self._verify) as client:
                resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            return [item["embedding"] for item in data["data"]]
        except Exception as e:
            raise LLMError(f"LLM embedding failed: {e}") from e

    async def health(self) -> bool:
        """Cheap availability probe (non-fatal at startup)."""
        try:
            async with httpx.AsyncClient(timeout=5.0, verify=self._verify) as client:
                resp = await client.get(f"{self.config['base_url'].rstrip('/')}/models", headers=self._headers())
            return resp.status_code < 500
        except Exception:  # noqa: BLE001
            return False
