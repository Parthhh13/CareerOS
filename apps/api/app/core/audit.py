"""Audit service — every action written to audit_logs (doc section 36)."""
from app.core.logging import get_trace_id
from app.db.base import AuditLog, ToolCall
from app.db.session import get_session_factory


class Audit:
    async def tool_call(
        self,
        tool: str,
        permission: str,
        parameters: dict,
        result_summary: str | None = None,
        status: str = "ok",
        latency_ms: int | None = None,
        run_id: int | None = None,
        user_id: int | None = None,
    ) -> None:
        factory = get_session_factory()
        async with factory() as session:
            session.add(
                ToolCall(
                    trace_id=get_trace_id(),
                    run_id=run_id,
                    tool=tool,
                    permission=permission,
                    parameters=parameters,
                    result_summary=result_summary,
                    status=status,
                    latency_ms=latency_ms,
                )
            )
            session.add(
                AuditLog(
                    trace_id=get_trace_id(),
                    user_id=user_id,
                    action=f"TOOL_{tool.upper()}",
                    actor="agent",
                    reason=None,
                    parameters=parameters,
                    results={"summary": result_summary[:500] if result_summary else None, "status": status},
                )
            )
            await session.commit()

    async def action(
        self,
        action: str,
        actor: str = "system",
        reason: str | None = None,
        parameters: dict | None = None,
        results: dict | None = None,
        user_id: int | None = None,
    ) -> None:
        factory = get_session_factory()
        async with factory() as session:
            session.add(
                AuditLog(
                    trace_id=get_trace_id(),
                    user_id=user_id,
                    action=action,
                    actor=actor,
                    reason=reason,
                    parameters=parameters or {},
                    results=results or {},
                )
            )
            await session.commit()


audit = Audit()
