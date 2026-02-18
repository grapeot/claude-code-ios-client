"""Claude Agent SDK integration with logging for server visibility."""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..services.session_manager import SessionManager

logger = logging.getLogger(__name__)


def make_logging_options(
    cwd: str | Path,
    session_id: str,
    model: str | None = None,
) -> "ClaudeAgentOptions":
    """Build ClaudeAgentOptions with stderr and hooks that log to server."""
    from claude_agent_sdk import ClaudeAgentOptions
    from claude_agent_sdk.types import (
        HookContext,
        HookInput,
        HookJSONOutput,
        HookMatcher,
    )

    def stderr_callback(line: str) -> None:
        """Log CLI stderr output - shows SDK/subprocess activity."""
        line = line.rstrip()
        if line:
            logger.info("[SDK stderr] %s", line)

    async def log_hook(
        input_data: HookInput,
        tool_use_id: str | None,
        context: HookContext,
    ) -> HookJSONOutput:
        """Log hook events - tool use, notifications, etc."""
        event = input_data.get("hook_event_name", "unknown")
        if event == "PreToolUse":
            tool = input_data.get("tool_name", "?")
            inp = input_data.get("tool_input", {})
            summary = _summarize_input(inp)
            logger.info("[SDK] PreToolUse: %s %s", tool, summary)
        elif event == "PostToolUse":
            tool = input_data.get("tool_name", "?")
            logger.info("[SDK] PostToolUse: %s completed", tool)
        elif event == "PostToolUseFailure":
            tool = input_data.get("tool_name", "?")
            err = input_data.get("error", "?")
            logger.warning("[SDK] PostToolUseFailure: %s - %s", tool, err)
        elif event == "UserPromptSubmit":
            prompt = input_data.get("prompt", "")[:80]
            logger.info("[SDK] UserPromptSubmit: %s...", prompt)
        elif event == "Notification":
            msg = input_data.get("message", "?")
            logger.info("[SDK] Notification: %s", msg)
        elif event == "SubagentStart":
            logger.info("[SDK] SubagentStart")
        elif event == "SubagentStop":
            logger.info("[SDK] SubagentStop")
        return {}

    def _summarize_input(inp: dict[str, Any]) -> str:
        if not inp:
            return "{}"
        parts = []
        for k, v in list(inp.items())[:3]:
            if isinstance(v, str) and len(v) > 40:
                v = v[:40] + "..."
            parts.append(f"{k}={v!r}")
        return " ".join(parts)

    # Matcher=None typically means match all for hooks that support it
    log_matcher = HookMatcher(matcher=None, hooks=[log_hook])

    opts = ClaudeAgentOptions(
        cwd=str(Path(cwd).resolve()),
        permission_mode="acceptEdits",  # Auto-accept file edits for MVP
        stderr=stderr_callback,
        hooks={
            "PreToolUse": [log_matcher],
            "PostToolUse": [log_matcher],
            "PostToolUseFailure": [log_matcher],
            "UserPromptSubmit": [log_matcher],
            "Notification": [log_matcher],
            "SubagentStart": [log_matcher],
            "SubagentStop": [log_matcher],
        },
    )
    if model:
        opts.model = model
    return opts


async def run_query(
    prompt: str,
    cwd: str | Path,
    session_manager: "SessionManager",
    session_id: str,
    assistant_message_id: str,
    model: str | None = None,
) -> None:
    """Run Claude query and stream results to session_manager."""
    import os

    from ..core.config import get_anthropic_api_key, settings
    from claude_agent_sdk import query
    from claude_agent_sdk.types import AssistantMessage, TextBlock

    api_key = get_anthropic_api_key()
    if not api_key:
        logger.warning("[Agent] ANTHROPIC_API_KEY/ANTHROPIC_AUTH_TOKEN not set - using mock response")
        await session_manager.append_streaming_text(
            session_id, assistant_message_id,
            "\n[Mock] Claude Agent SDK requires ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN. "
            "Copy .env.example to .env and set your key.\n"
        )
        await session_manager.complete_message(session_id, assistant_message_id)
        return

    # Inject .env config into environment for Claude Agent SDK (it reads from os.environ)
    os.environ["ANTHROPIC_API_KEY"] = api_key
    if settings.anthropic_base_url:
        os.environ["ANTHROPIC_BASE_URL"] = settings.anthropic_base_url
    if settings.claude_code_disable_nonessential_traffic:
        os.environ["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = settings.claude_code_disable_nonessential_traffic

    opts = make_logging_options(cwd=cwd, session_id=session_id, model=model)
    logger.info("[Agent] Starting query for session %s: %s...", session_id[:8], prompt[:60])

    try:
        async for msg in query(prompt=prompt, options=opts):
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock) and block.text:
                        await session_manager.append_streaming_text(
                            session_id, assistant_message_id, block.text
                        )
        await session_manager.complete_message(session_id, assistant_message_id)
        logger.info("[Agent] Query completed for session %s", session_id[:8])
    except Exception as e:
        logger.exception("[Agent] Query failed for session %s: %s", session_id[:8], e)
        await session_manager.append_streaming_text(
            session_id, assistant_message_id, f"\n\n[Error: {e}]"
        )
        await session_manager.complete_message(session_id, assistant_message_id)
