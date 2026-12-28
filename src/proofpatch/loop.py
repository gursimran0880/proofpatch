"""The agent loop: ask the model, check permission, run the tool, repeat."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from proofpatch.context import trim
from proofpatch.messages import Message, ToolCall, Usage
from proofpatch.models.base import BadToolCallError, Model, ModelError
from proofpatch.permissions import Approver, Decision, Policy, deny_when_unattended
from proofpatch.session import SessionLog
from proofpatch.textsafe import Redactor
from proofpatch.tools import TOOLS, Toolbox, ToolError


@dataclass(frozen=True)
class Limits:
    max_steps: int = 25  # One step is one request to the model.
    max_seconds: float = 900.0
    max_calls_per_step: int = 8
    max_repeats: int = 4
    context_tokens: int = 30_000


@dataclass
class LoopResult:
    stop_reason: str  # finished | step_limit | time_limit | stuck | model_error
    text: str = ""
    error: str = ""


@dataclass
class AgentLoop:
    model: Model
    toolbox: Toolbox
    policy: Policy
    log: SessionLog
    limits: Limits = field(default_factory=Limits)
    approver: Approver = deny_when_unattended
    redactor: Redactor = field(default_factory=Redactor)
    clock: Callable[[], float] = time.monotonic

    def __post_init__(self) -> None:
        # Counters span several `run` calls, so a retry cannot reset the limits.
        self.steps = 0
        self.usage = Usage()
        self.tool_counts: dict[str, int] = {}
        self.denied = 0
        self._deadline = self.clock() + self.limits.max_seconds

    def run(self, messages: list[Message]) -> LoopResult:
        """Extend `messages` in place until the model stops calling tools or a limit is hit."""
        last_signature, repeats, empty_replies, malformed = "", 0, 0, 0
        budget = min(self.limits.context_tokens, self.model.context_tokens)
        while True:
            if self.steps >= self.limits.max_steps:
                return self._stop("step_limit")
            if self.clock() >= self._deadline:
                return self._stop("time_limit")
            self.steps += 1
            try:
                reply = self.model.complete(trim(messages, budget), TOOLS)
            except BadToolCallError as error:
                malformed += 1
                self.log.write("bad_tool_call", step=self.steps, error=str(error))
                if malformed >= 3:
                    return self._stop("stuck", error="the model kept sending malformed tool calls")
                messages.append(
                    Message(
                        role="user",
                        text="Your last tool call was malformed. Use one of the listed tools and "
                        "valid JSON arguments.",
                    )
                )
                continue
            except ModelError as error:
                return self._stop("model_error", error=self.redactor.text(str(error)))

            message = reply.message
            self.usage.input_tokens += reply.usage.input_tokens
            self.usage.output_tokens += reply.usage.output_tokens
            messages.append(message)
            self.log.write(
                "model",
                step=self.steps,
                text=message.text,
                calls=[{"name": c.name, "arguments": c.arguments} for c in message.tool_calls],
                input_tokens=reply.usage.input_tokens,
                output_tokens=reply.usage.output_tokens,
            )

            if not message.tool_calls:
                if message.text.strip():
                    return self._stop("finished", text=message.text)
                empty_replies += 1
                if empty_replies >= 3:
                    return self._stop("stuck", error="the model kept sending empty replies")
                messages.append(
                    Message(
                        role="user", text="Your reply was empty. Call a tool, or explain the fix."
                    )
                )
                continue

            signature = json.dumps(
                [[c.name, c.arguments] for c in message.tool_calls], sort_keys=True, default=str
            )
            repeats = repeats + 1 if signature == last_signature else 1
            last_signature = signature
            for index, call in enumerate(message.tool_calls):
                # Every call needs an answer, even one that is skipped.
                if index < self.limits.max_calls_per_step:
                    text = self._handle(call)
                else:
                    text = "error: too many tool calls in one step; this one was skipped"
                messages.append(
                    Message(role="tool", text=text, tool_call_id=call.id, tool_name=call.name)
                )
            if repeats >= self.limits.max_repeats:
                return self._stop("stuck", error="the model repeated the same action")

    def _handle(self, call: ToolCall) -> str:
        self.tool_counts[call.name] = self.tool_counts.get(call.name, 0) + 1
        try:
            arguments = self.toolbox.parse(call.name, call.arguments)
        except ToolError as error:
            return self._finish_call(call, "invalid", "", f"error: {error}")

        checked = arguments.model_dump()
        verdict = self.policy.check(call.name, checked)
        decision = verdict.decision.value
        if verdict.decision is Decision.ASK:
            approved = self.approver(call.name, checked, verdict)
            decision = "ask:approved" if approved else "ask:refused"
            if not approved:
                self.denied += 1
                return self._finish_call(
                    call, decision, verdict.reason, f"error: not approved: {verdict.reason}"
                )
        elif verdict.decision is Decision.DENY:
            self.denied += 1
            return self._finish_call(
                call, decision, verdict.reason, f"error: denied: {verdict.reason}"
            )

        try:
            result = self.toolbox.execute(arguments)
        except ToolError as error:
            result = f"error: {error}"
        return self._finish_call(call, decision, verdict.reason, result)

    def _finish_call(self, call: ToolCall, decision: str, reason: str, result: str) -> str:
        result = self.redactor.text(result)
        self.log.write(
            "tool",
            step=self.steps,
            name=call.name,
            arguments=call.arguments,
            decision=decision,
            reason=reason,
            result=result,
        )
        return result

    def _stop(self, reason: str, text: str = "", error: str = "") -> LoopResult:
        self.log.write("stop", reason=reason, steps=self.steps, error=error)
        return LoopResult(reason, text, error)
