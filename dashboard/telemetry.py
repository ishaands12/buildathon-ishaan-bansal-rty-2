"""Normalize harness events and extract evidence for replay experiments."""

from datetime import datetime, timezone

COMPONENTS = {
    "SKILL_LOADED": "Skill", "TOOL_CALL": "Tools", "LOOKAHEAD": "Tools",
    "ERROR": "Guardrails", "VERIFY_FAIL": "Verifier", "MOVE_VERIFIED": "Verifier",
    "BUDGET": "Guardrails", "STRATEGY": "Memory", "MEMORY_LOADED": "Memory",
    "CRITIC": "Coach", "RECOVERY": "Coach", "POLICY_TRIAL": "Coach",
    "POLICY_DECISION": "Coach", "CHAT_MESSAGE": "Cross-chat", "MODEL_MOVE": "Model",
    "MODEL_BUDGET": "Model", "MODEL_UNAVAILABLE": "Model", "LESSON_SAVED": "Memory",
}
LEVELS = {
    "ERROR": "error", "VERIFY_FAIL": "error", "BUDGET": "warning",
    "MODEL_UNAVAILABLE": "warning", "MODEL_BUDGET": "warning", "TOOL_CALL": "debug", "MOVE_VERIFIED": "debug",
}


def envelope(kind):
    return dict(component=COMPONENTS.get(kind, "Loop"), level=LEVELS.get(kind, "info"),
                timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"))


def trial_evidence(events, *, injected_failure=False):
    faults = [event for event in events
              if event["type"] in {"ERROR", "VERIFY_FAIL"}
              and not (injected_failure and event.get("move") == "invalid-demo-move")]
    if faults:
        return "rejected proposals", [event["id"] for event in faults[-3:]]
    stalls = [event for event in events if event["type"] == "BUDGET"
              or (event["type"] == "CRITIC" and event.get("hint") == "progress stalled")]
    if stalls:
        return "stalled progress", [event["id"] for event in stalls[-3:]]
    return "completed run", [events[-1]["id"]]
