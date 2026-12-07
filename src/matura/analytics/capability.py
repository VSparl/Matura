"""Pydantic AI lifecycle capability used for request and tool analytics.

The capability observes model-request and tool-execution boundaries and forwards
identity, timing, usage and guardrail metadata to `AnalyticsRecorder`. Recording
failures are logged and never interrupt the agent run.

This file was written by AI and corrected by a human.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TypedDict, override

from pydantic import ValidationError
from pydantic_ai import AgentRunResult, ModelRetry, RunContext, ToolDefinition
from pydantic_ai.capabilities import (
    AbstractCapability,
    RawToolArgs,
    ValidatedToolArgs,
    WrapModelRequestHandler,
    WrapToolExecuteHandler,
)
from pydantic_ai.exceptions import ToolRetryError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import ModelRequestContext

from matura.analytics.events import compact_json
from matura.analytics.recorder import AnalyticsRecorder

__all__ = ["AnalyticsCapability", "GuardrailViolation"]


class GuardrailViolation(ModelRetry):
    """A `ModelRetry` carrying machine-readable guardrail metadata.

    The agent-visible message is unchanged relative to a normal `ModelRetry`;
    analytics consumers can classify the event without parsing prose.
    """

    def __init__(
        self,
        message: str,
        *,
        guardrail_type: str = "UNKNOWN",
        severity: str = "warning",
        action_taken: str = "retry",
        limit_name: str = "",
        threshold: int | float | None = None,
        observed: int | float | None = None,
        tool_name: str = "",
        args_hash: str = "",
        event_recorded: bool = False,
        **metadata: object,
    ) -> None:
        super().__init__(message)
        self.guardrail_type: str = guardrail_type
        self.severity: str = severity
        self.action_taken: str = action_taken
        self.limit_name: str = limit_name
        self.threshold: int | float | None = threshold
        self.observed: int | float | None = observed
        self.tool_name: str = tool_name
        self.args_hash: str = args_hash
        self.event_recorded: bool = event_recorded
        self.metadata: dict[str, object] = metadata


def _content_length(value: object) -> int:
    if value is None:
        return 0
    if isinstance(value, str):
        return len(value)
    try:
        return len(compact_json(value))
    except (TypeError, ValueError):
        return len(str(value))


def _messages_char_count(messages: Iterable[ModelMessage]) -> int:
    total = 0
    for message in messages:
        parts = getattr(message, "parts", ()) or ()
        for part in parts:
            total += _content_length(getattr(part, "content", None))
    return total


def _model_name(request_context: ModelRequestContext) -> str:
    return str(request_context.model.model_name or request_context.model_id or "")


class RequestContextEntry(TypedDict):
    """In-flight request metadata kept between capability lifecycle hooks."""

    request_id: str
    run_step: int
    model_name: str
    context_message_count: int
    context_char_count: int


@dataclass
class AnalyticsCapability(AbstractCapability[object]):
    """Observe every non-output tool call and model request for one agent."""

    recorder: AnalyticsRecorder
    agent_id: str
    role: str = ""
    team: str = ""
    _open_requests: list[RequestContextEntry] = field(
        default_factory=list, init=False, repr=False
    )

    def _context_values(self) -> dict[str, str]:
        """Return the identity fields shared by recorder calls."""
        return {
            "agent_id": self.agent_id,
            "role": self.role,
            "team": self.team,
        }

    def _open_request_for(
        self, request_id: str | None = None
    ) -> RequestContextEntry | None:
        """Find an open request by ID, or return the most recent one."""
        if request_id is not None:
            for entry in reversed(self._open_requests):
                if entry.get("request_id") == request_id:
                    return entry
            return None
        return self._open_requests[-1] if self._open_requests else None

    def _start_request(
        self, ctx: RunContext[object], request_context: ModelRequestContext
    ) -> RequestContextEntry:
        """Capture request identity and context size before the model call."""
        request_id = uuid.uuid4().hex
        messages = request_context.messages
        entry: RequestContextEntry = {
            "request_id": request_id,
            "run_step": ctx.run_step,
            "model_name": _model_name(request_context),
            "context_message_count": len(messages),
            "context_char_count": _messages_char_count(messages),
        }
        _ = self.recorder.start_request(
            request_id=request_id,
            agent_id=self.agent_id,
            role=self.role,
            team=self.team,
            model_name=entry["model_name"],
            model_attempt=(
                self.recorder.active_turn.get("model_attempt")
                if self.recorder.active_turn
                else None
            ),
            context_message_count=entry["context_message_count"],
            context_char_count=entry["context_char_count"],
            request_step=entry["run_step"],
        )
        self._open_requests.append(entry)
        return entry

    @override
    async def before_model_request(
        self, ctx: RunContext[object], request_context: ModelRequestContext
    ) -> ModelRequestContext:
        """Open a request record for every model call."""
        try:
            _ = self._start_request(ctx, request_context)
        except Exception:  # Analytics must never abort a run
            self.recorder.logger.exception("Failed to start request analytics")
        return request_context

    @override
    async def after_model_request(
        self,
        ctx: RunContext[object],
        *,
        request_context: ModelRequestContext,
        response: ModelResponse,
    ) -> ModelResponse:
        """Close the matching request record after a successful response."""
        try:
            entry = self._open_request_for()
            if entry is not None:
                self._open_requests.remove(entry)
                self.recorder.finish_request(
                    entry["request_id"],
                    success=True,
                    response=response,
                    model_name=response.model_name or entry["model_name"],
                    provider_name=response.provider_name,
                    finish_reason=response.finish_reason,
                    response_message_count=1,
                    response_part_count=len(response.parts),
                    context_message_count=entry["context_message_count"],
                    context_char_count=entry["context_char_count"],
                    request_step=entry["run_step"],
                )
        except Exception:  # Analytics shouldn't crash everything
            self.recorder.logger.exception("Failed to finish request analytics")
        return response

    @override
    async def wrap_model_request(
        self,
        ctx: RunContext[object],
        *,
        request_context: ModelRequestContext,
        handler: WrapModelRequestHandler,
    ) -> ModelResponse:
        """Close request analytics when the model call raises or succeeds."""
        # Create a best-effort request entry and keep failures observable
        if self._open_request_for() is None:
            _ = self._start_request(ctx, request_context)
        try:
            return await handler(request_context)
        except BaseException as error:
            try:
                entry = self._open_request_for()
                if entry is not None:
                    self._open_requests.remove(entry)
                    self.recorder.finish_request(
                        entry["request_id"],
                        success=False,
                        error=error,
                        model_name=entry["model_name"],
                        context_message_count=entry["context_message_count"],
                        context_char_count=entry["context_char_count"],
                        request_step=entry["run_step"],
                    )
            except Exception:
                self.recorder.logger.exception("Failed to record failed model request")
            raise

    @override
    async def on_tool_validate_error(
        self,
        ctx: RunContext[object],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: RawToolArgs,
        error: ValidationError | ModelRetry,
    ) -> ValidatedToolArgs:
        """Record schema-validation failures as guardrail events."""
        try:
            tool_name = tool_def.name or call.tool_name
            raw_args = call.args
            error_message = str(error)
            tool_call_id = call.tool_call_id or uuid.uuid4().hex
            _ = self.recorder.record_tool_call(
                tool_name,
                tool_call_id=tool_call_id,
                success=False,
                failure_stage="validation",
                error=error,
                error_message=error_message,
                guardrail_type="TOOL_VALIDATION_FAILED",
                args=raw_args,
                agent_id=self.agent_id,
                role=self.role,
                team=self.team,
                request_step=ctx.run_step,
            )
            _ = self.recorder.record_guardrail(
                "TOOL_VALIDATION_FAILED",
                message=error_message,
                action_taken="retry",
                tool_name=tool_name,
                tool_args_hash=self.recorder.latest_tool_args_hash(tool_call_id),
                agent_id=self.agent_id,
            )
        except Exception:
            self.recorder.logger.exception("Failed to record tool validation analytics")
        raise error

    @override
    async def wrap_tool_execute(
        self,
        ctx: RunContext[object],
        *,
        call: ToolCallPart,
        tool_def: ToolDefinition,
        args: ValidatedToolArgs,
        handler: WrapToolExecuteHandler,
    ) -> object:
        """Record tool start, success, retry and failure boundaries."""
        tool_call_id = call.tool_call_id or uuid.uuid4().hex
        tool_name = tool_def.name or call.tool_name
        try:
            _ = self.recorder.start_tool_call(
                tool_name,
                tool_call_id=tool_call_id,
                args=args,
                agent_id=self.agent_id,
                role=self.role,
                team=self.team,
                retry_number=ctx.retry,
                max_retries=ctx.max_retries,
                request_step=ctx.run_step,
            )
            _ = self.recorder.begin_tool_context(
                tool_call_id,
                tool_name,
                agent_id=self.agent_id,
                request_step=ctx.run_step,
            )
        except Exception:
            self.recorder.logger.exception("Failed to start tool analytics")

        try:
            result = await handler(args)
        except BaseException as error:
            try:
                # Separate guardrail retries from ordinary execution failures
                guardrail_type = str(getattr(error, "guardrail_type", "") or "")
                context_guardrail_recorded = False
                tool_context = self.recorder.get_tool_context(tool_call_id)
                if tool_context is not None:
                    if not guardrail_type:
                        guardrail_type = str(
                            tool_context.get("guardrail_type", "") or ""
                        )
                    context_guardrail_recorded = bool(
                        tool_context.get("guardrail_recorded", False)
                    )
                # Pydantic retries and guardrails use different failure stages
                is_retry = isinstance(error, (ModelRetry, ToolRetryError)) or bool(
                    guardrail_type
                )
                failure_stage = (
                    "guardrail"
                    if guardrail_type
                    else ("retry" if is_retry else "execution")
                )
                self.recorder.finish_tool_call(
                    tool_call_id,
                    success=False,
                    failure_stage=failure_stage,
                    error=error,
                    guardrail_type=guardrail_type,
                )
                if (
                    guardrail_type
                    and not bool(getattr(error, "event_recorded", False))
                    and not context_guardrail_recorded
                ):
                    _ = self.recorder.record_guardrail(
                        guardrail_type,
                        message=str(error),
                        action_taken=str(getattr(error, "action_taken", "retry")),
                        tool_name=tool_name,
                        tool_args_hash=self.recorder.latest_tool_args_hash(
                            tool_call_id
                        ),
                        agent_id=self.agent_id,
                        severity=str(getattr(error, "severity", "warning")),
                        limit_name=str(getattr(error, "limit_name", "")),
                        threshold=getattr(error, "threshold", None),
                        observed=getattr(error, "observed", None),
                    )
            except Exception:
                self.recorder.logger.exception("Failed to record failed tool analytics")
            finally:
                self.recorder.end_tool_context(tool_call_id)
            raise

        try:
            self.recorder.finish_tool_call(
                tool_call_id,
                success=True,
                result=result,
                request_step=ctx.run_step,
            )
        except Exception:
            self.recorder.logger.exception("Failed to finish tool analytics")
        finally:
            self.recorder.end_tool_context(tool_call_id)
        return result

    @override
    async def after_run(
        self, ctx: RunContext[object], *, result: AgentRunResult[object]
    ) -> AgentRunResult[object]:
        """Pass the completed run through unchanged."""
        return result
