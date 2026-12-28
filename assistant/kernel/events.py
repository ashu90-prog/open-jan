"""Typed event stream.

Every observable thing the assistant does becomes an Event. The event stream is
the single source of truth for the UI, the transcript, the log file and any
external program watching over the control API. This is the one idea worth
keeping from UI-TARS-desktop: when the UI is a projection of an event log
rather than a thing you mutate, the TUI, the voice layer and a remote client
all stay in step for free, and replaying a session is just replaying events.

Events serialise to NDJSON, the same wire format Opensky's CLI emits, so our
log files and its `--json` output can be read by the same tooling.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class EventType(str, Enum):
    # conversation
    USER_INPUT = "user_input"
    ASSISTANT_TEXT = "assistant_text"
    ASSISTANT_DELTA = "assistant_delta"
    # reasoning / planning
    PLAN = "plan"
    STEP = "step"
    # tools
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    # approvals
    APPROVAL_REQUEST = "approval_request"
    APPROVAL_RESULT = "approval_result"
    # desktop control
    ACTION = "action"
    ACTION_RESULT = "action_result"
    # background agent jobs
    JOB_STARTED = "job_started"
    JOB_OUTPUT = "job_output"
    JOB_FINISHED = "job_finished"
    # vault / memory
    VAULT_WRITE = "vault_write"
    MEMORY_WRITE = "memory_write"
    # voice
    VOICE_STATE = "voice_state"
    TRANSCRIPT = "transcript"
    SPEAK = "speak"
    # lifecycle
    STATUS = "status"
    ERROR = "error"
    DONE = "done"


@dataclass
class Event:
    type: EventType
    data: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    ts: float = field(default_factory=time.time)
    turn: int = 0

    def to_json(self) -> str:
        d = asdict(self)
        d["type"] = self.type.value
        return json.dumps(d, ensure_ascii=False, default=str)

    @property
    def text(self) -> str:
        return str(self.data.get("text", ""))


_SECRET_KEY = re.compile(r"pass(word|wd|phrase)?$|^password|secret|token$|api_?key|private_?key|^(pin|otp|cvv)$", re.I)
# Tools whose arguments or answers are themselves the secret, whatever they are called.
_SECRET_TOOLS = {"password_strength", "password_leaked", "audit_passwords", "encrypt_text", "decrypt_text",
                 "make_password", "make_passphrase", "make_secret_key", "wifi_password", "totp_code",
                 "secure_note", "hide_secrets", "check_card_number", "coupon_codes"}


def masked(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """The arguments as they may be logged, shown or learned: secrets are left out."""
    hide = tool in _SECRET_TOOLS
    return {k: "[hidden]" if (hide and isinstance(v, str)) or _SECRET_KEY.search(k) else v
            for k, v in arguments.items()}


def masked_result(tool: str, text: str) -> str:
    return "[hidden: this tool handles secrets]" if tool in _SECRET_TOOLS else text


def ev(t: EventType, **data: Any) -> Event:
    """Terse constructor: ev(EventType.STATUS, text="ready")."""
    return Event(type=t, data=data)
