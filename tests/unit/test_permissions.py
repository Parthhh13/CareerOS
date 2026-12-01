"""Permission layer tests (doc sections 23, 25, 38).

Critical invariant 2 foundation: "prepare but don't submit" => EXTERNAL_HIGH_IMPACT
tools require approval below their auto-execute level.
"""
import pytest
from app.security.permissions import Permission, ToolRegistry, execute_tool, requires_approval


def test_permission_levels():
    assert requires_approval(Permission.READ_ONLY, 1) is False
    assert requires_approval(Permission.WRITE_LOCAL, 1) is True
    assert requires_approval(Permission.WRITE_LOCAL, 2) is False
    assert requires_approval(Permission.EXTERNAL_HIGH_IMPACT, 3) is True
    assert requires_approval(Permission.EXTERNAL_HIGH_IMPACT, 4) is False


async def test_registry_register_and_schema():
    registry = ToolRegistry()

    @registry.register("t_read", "read thing", Permission.READ_ONLY)
    async def t_read() -> dict:
        return {"ok": True}

    @registry.register("t_submit", "submit application", Permission.EXTERNAL_HIGH_IMPACT)
    async def t_submit() -> dict:
        return {"submitted": True}

    schema = registry.schema()
    names = {t["name"] for t in schema}
    assert {"t_read", "t_submit"} <= names
    assert registry.get("t_submit").permission == Permission.EXTERNAL_HIGH_IMPACT


async def test_sensitive_tool_requires_approval_at_low_autonomy():
    """EXTERNAL_HIGH_IMPACT at autonomy 2 -> approval_required, handler NOT called."""
    registry = ToolRegistry()
    called = []

    @registry.register("submit_application", "submit", Permission.EXTERNAL_HIGH_IMPACT)
    async def submit() -> dict:
        called.append(True)
        return {"submitted": True}

    result = await execute_tool("submit_application", {}, autonomy_level=2, tool_registry=registry)
    assert result["status"] == "approval_required"
    assert called == []  # handler never ran


async def test_sensitive_tool_executes_at_high_autonomy():
    registry = ToolRegistry()

    @registry.register("submit_application", "submit", Permission.EXTERNAL_HIGH_IMPACT)
    async def submit() -> dict:
        return {"submitted": True}

    result = await execute_tool("submit_application", {}, autonomy_level=4, tool_registry=registry)
    assert result == {"submitted": True}


async def test_read_only_tool_auto_executes():
    registry = ToolRegistry()

    @registry.register("search", "search", Permission.READ_ONLY)
    async def search(q: str) -> dict:
        return {"q": q}

    result = await execute_tool("search", {"q": "ai engineer"}, autonomy_level=1, tool_registry=registry)
    assert result == {"q": "ai engineer"}


async def test_tool_error_surfaces_not_silent():
    """Doc section 45: never silently fail."""
    registry = ToolRegistry()

    @registry.register("boom", "boom", Permission.READ_ONLY)
    async def boom() -> dict:
        raise ValueError("boom")

    with pytest.raises(Exception, match="boom"):
        await execute_tool("boom", {}, autonomy_level=2, tool_registry=registry)
