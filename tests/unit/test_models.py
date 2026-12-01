"""Model router tests (doc section 5)."""
import pytest
from app.core.config import get_settings
from app.core.models import LLMClient, ModelRouter


def test_router_resolves_chat_to_local(llm_env):
    router = ModelRouter()
    cfg = router.resolve("chat")
    assert cfg["base_url"] == "http://mock-llm:9/v1"
    assert cfg["model"] == "test-model"


def test_router_resolves_embedding(llm_env):
    s = get_settings()
    router = ModelRouter()
    cfg = router.resolve("embedding")
    # embedding endpoint falls back to chat endpoint when not separately set
    assert cfg["base_url"] == s.llm_base_url


def test_router_cloud_vision_not_configured(llm_env):
    router = ModelRouter()
    with pytest.raises(NotImplementedError):
        router.resolve("cloud")
    with pytest.raises(NotImplementedError):
        router.resolve("vision")


def test_llm_configured_flag(llm_env):
    assert get_settings().llm_configured is True


def test_llm_configured_false_with_placeholder(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "change-me")
    get_settings.cache_clear()
    assert get_settings().llm_configured is False
    get_settings.cache_clear()


def test_health_probe_graceful():
    """Health probe must never raise — unreachable endpoint returns False."""
    client = LLMClient({"base_url": "http://unreachable:1/v1", "api_key": "x", "model": "m"})
    import asyncio

    assert asyncio.run(client.health()) is False
