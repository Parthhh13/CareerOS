"""Permission layer (doc sections 23, 38).

Tool categories:
  READ_ONLY            - search/analyze/read
  WRITE_LOCAL          - create resumes/notes/drafts, update policy
  EXTERNAL_LOW_RISK    - queue messages, create drafts/reminders
  EXTERNAL_HIGH_IMPACT - submit application, send email/message (approval required by default)
"""
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.core.logging import get_logger
from app.core.models import LLMError

log = get_logger(__name__)


class Permission(str, Enum):
    READ_ONLY = "READ_ONLY"
    WRITE_LOCAL = "WRITE_LOCAL"
    EXTERNAL_LOW_RISK = "EXTERNAL_LOW_RISK"
    EXTERNAL_HIGH_IMPACT = "EXTERNAL_HIGH_IMPACT"


# Autonomy levels (doc section 23): what each level may auto-execute.
LEVEL_AUTO: dict[Permission, int] = {
    Permission.READ_ONLY: 1,
    Permission.WRITE_LOCAL: 2,
    Permission.EXTERNAL_LOW_RISK: 3,
    Permission.EXTERNAL_HIGH_IMPACT: 4,
}


def requires_approval(permission: Permission, autonomy_level: int) -> bool:
    return autonomy_level < LEVEL_AUTO[permission]


@dataclass
class Tool:
    name: str
    description: str
    permission: Permission
    handler: Callable[..., Awaitable[dict[str, Any]]]


class ToolRegistry:
    """Controlled tool exposure for the orchestrator — the LLM gets no arbitrary access."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, name: str, description: str, permission: Permission) -> Callable:
        def decorator(fn: Callable[..., Awaitable[dict[str, Any]]]) -> Tool:
            tool = Tool(name=name, description=description, permission=permission, handler=fn)
            self._tools[name] = tool
            return tool

        return decorator

    def get(self, name: str) -> Tool:
        return self._tools[name]

    def list(self) -> "list[Tool]":
        return list(self._tools.values())

    def schema(self) -> "list[dict]":
        return [
            {"name": t.name, "description": t.description, "permission": t.permission.value}
            for t in self._tools.values()
        ]


registry = ToolRegistry()


async def execute_tool(
    name: str,
    parameters: dict[str, Any],
    autonomy_level: int = 2,
    run_id: int | None = None,
    audit=None,
    tool_registry: ToolRegistry | None = None,
) -> dict[str, Any]:
    """Execute a registered tool, writing a tool_calls row and audit_log (doc section 36).

    EXTERNAL_HIGH_IMPACT tools require approval when autonomy level is below the
    tool's auto-execute level — enforced here, foundational for invariant 2
    ("prepare but don't submit" => submission tool never called).
    """

    reg = tool_registry or registry
    tool = reg.get(name)
    if requires_approval(tool.permission, autonomy_level):
        return {
            "status": "approval_required",
            "tool": name,
            "permission": tool.permission.value,
            "message": f"Tool '{name}' ({tool.permission.value}) requires human approval at autonomy level {autonomy_level}.",
        }

    started = time.perf_counter()
    status, result, error = "ok", None, None
    try:
        result = await tool.handler(**parameters)
    except Exception as e:  # noqa: BLE001
        status, error = "error", str(e)
        log.error("tool_execute_failed", tool=name, error=str(e))
    latency_ms = int((time.perf_counter() - started) * 1000)

    if audit is not None:
        await audit.tool_call(
            tool=name,
            permission=tool.permission.value,
            parameters=parameters,
            result_summary=str(result)[:500] if result else None,
            status=status,
            latency_ms=latency_ms,
            run_id=run_id,
        )
    if status == "error":
        raise LLMError(f"Tool '{name}' failed: {error}")
    return result
