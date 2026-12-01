"""Config tests."""
from app.core.config import get_settings


def test_defaults():
    s = get_settings()
    assert s.app_env in ("dev", "prod", "test")
    assert s.autonomy_level >= 0
    assert s.database_url.startswith("postgresql")


def test_embedding_fallback_to_llm_endpoint(monkeypatch):
    monkeypatch.setenv("EMBEDDING_BASE_URL", "")
    get_settings.cache_clear()
    s = get_settings()
    assert s.embedding_effective_base_url == s.llm_base_url
    get_settings.cache_clear()
