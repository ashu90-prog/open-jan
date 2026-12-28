"""Layered configuration.

Order of precedence (lowest first):
    defaults  ->  config/config.yaml  ->  config/presets/<preset>.yaml  ->  env

Presets are borrowed from OpenJarvis: one flag swaps a whole behaviour profile
(`--preset coding`, `--preset quiet`) instead of fifteen individual switches.

Secrets never live in this file. They are read from the environment or from
config/secrets.env, which is git-ignored.
"""

from __future__ import annotations

import copy
import os
import re
import sys
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - surfaced by doctor
    yaml = None

def _project_root() -> Path:
    """Where config/, vault/, logs/ and workflows/ live.

    In a PyInstaller build the package is inside a read-only bundle, so the
    writable project root is the folder holding the .exe. run_assistant.py sets
    ASSISTANT_ROOT; everything else falls back to the source tree.
    """
    env = os.getenv("ASSISTANT_ROOT")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


ROOT = _project_root()
CONFIG_DIR = ROOT / "config"

DEFAULTS: dict[str, Any] = {
    "identity": {
        "name": "Assistant",          # renaming the assistant = change this one line
        "short": "a",                 # CLI alias / wake word stem
        "owner": "Owner",
        "persona": "warm, quick and honest; plain words, no filler, never flatters",
        "site": "",                   # the owner's own site, for check_my_site
        "place": "",                  # used by `weather` when none is given
        "tone": "warm",               # warm | playful | straight
        "feelings": "full",           # full | quiet (no reasons) | off
        "check_ins": True,            # ask once how an exam or event went
        "call_me": "",                # empty: the owner's first name
    },
    "paths": {
        "vault": str(ROOT / "vault"),
        "skills": str(ROOT / "skills"),
        "logs": str(ROOT / "logs"),
        "db": str(ROOT / "logs" / "assistant.db"),
        "workflows": str(ROOT / "workflows"),
        "jobs": "",                   # finished documents; empty: Documents\\Jan
        "site_data": "",              # data off websites; empty: Documents\\Jan\\Website data
        # Read-only context sources. The Claude folder is a mirror that is
        # rewritten hourly, so we index it and never write into it.
        "context_sources": [],
    },
    "brain": {
        # A quick model talks while a stronger one thinks (brain/duo.py).
        "offers": True,                # "Should I ...?" after an answer, when there is a useful next step
        "duo": {"on": True, "patience_s": 1.8, "hands_s": 1.5,     # how long Jan waits for a result before saying that it is on it
                "talker": "jan-talk", "talker_beside": "cf/@cf/meta/llama-3.3-70b-instruct-fp8-fast", "worker": ["gemini/gemini-3-flash-preview", "gemini/gemini-3.5-flash-lite", "cf/@cf/openai/gpt-oss-120b"], "auditors": ["gemini/gemini-3.5-flash-lite", "gemini/gemini-3.1-flash-lite", "cf/@cf/openai/gpt-oss-120b"], "worker_wait_s": 12, "great_wait_s": 12,
                "great": ["nvidia/moonshotai/kimi-k3.1-pro"], "force": False},
        "provider": "",               # set by `assistant setup`
        "model": "",
        "fallbacks": [],              # ordered list of {provider, model}
        "max_offered_tools": 18,      # best matches sent to the model per message
        "vision_provider": "",
        "vision_model": "",
        "temperature": 0.2,
        "max_tokens": 4096,
        "context_budget": 24000,      # chars of prompt context we allow
        "base_url": "",               # only for an OpenAI-compatible gateway
        "free_models": True,          # add free providers (catalog.py) to the chain
        "free_off": [],               # ones switched off
        "free_on": [],                # ones that may log prompts, switched on by the owner
        "audit": True,                # another model tests the result of a hard job against the order
        "hedge_s": 6,                 # silent for this long: ask the next model too
        "deliberate": True,           # sketch 2-3 approaches before hard requests
    },
    "permissions": {
        # Tiered, defaulting to the safe end. Mirrors Roamies/OpenUltron:
        # reading is free, acting asks, dangerous things always ask.
        "read_files": True,
        "write_files": "ask",         # True | False | "ask"
        "run_commands": "ask",
        # Single, reversible UI actions (open / scroll / press / type / click a
        # named control) run WITHOUT asking -- this is what Opensky does with
        # its built-ins, and an assistant that asks before every click is not
        # controlling the computer, it is narrating it. Multi-step plans still
        # get a preview and a code, and the dangerous-verb list still always
        # asks regardless of this setting.
        "instant_desktop": True,
        # The "Auto" button in the window. While on, NOTHING asks -- including
        # the normally-undowngradable dangerous tier. It is deliberately not
        # persisted: it resets to off every launch, so a session spent letting
        # Jan run freely cannot silently become the permanent setting.
        "auto_approve": False,
        "telegram_always": True,       # "Always allow" for what the paired chat asks from Telegram: on as the owner wished, off with its switch in the window
        "control_desktop": "ask",   # governs multi-step desktop_plan only
        "launch_agents": "ask",
        "network": True,
        "allow_roots": [str(Path.home() / "Documents"), str(Path.home() / "Desktop")],
        "extra_write_roots": [],      # more folders tools may write to
        "deny_globs": ["**/.env", "**/secrets*", "**/*.key", "**/*.pem", "**/id_rsa*"],
    },
    "desktop": {
        "enabled": True,
        "opensky_cli": "",            # path to opensky repo checkout (enables its CLI tier)
        "opensky_exe": str(Path.home() / "AppData/Local/Programs/opensky/Opensky.exe"),
        "abort_key": "esc",           # pressed twice = hard stop
        "max_steps": 12,
        "step_delay_ms": 30,
        "beside": True,               # Jan works on its own screen and asks before it takes the mouse
        "jan_screen": "laptop",       # laptop | a number from list_monitors | off
        "planners": ["jan-fast", "jan-talk"],   # quick models asked side by side for steps on screen; the first plan wins
        "away": False,                # the owner is away: use the mouse freely (off again at each start)
    },
    "voice": {
        "enabled": False,             # typing is primary; voice is opt-in
        "speak_replies": False,       # when True, every reply is spoken
        "stt_engine": "auto",         # parakeet when its model is there, else vosk
        "stt_model": "vosk-model-en-us-0.22-lgraph",
        "stt_compute": "int8",
        # What is said to Jan is written down by Whisper through the gateway (Hindi, English, mixed).
        "cloud": True,
        "cloud_model": "groq/whisper-large-v3",
        "hindi_voice": "hi_IN-priyamvada-medium",
        "persona_voice": "friday",    # friday, jarvis, or "" for the light Piper voice
        # Repair mis-heard names against the owner's own vocabulary.
        "lexicon": True,
        "tts_engine": "piper",
        "tts_voice": "en_US-amy-medium",
        "wake_word": "name",          # "name" = its own name, "" = answer everything said
        "pause_s": 0.7,               # quiet that ends a sentence
        "follow_up_s": 8,             # after a reply, no name needed for this long
        "microphone": "",             # empty = the Windows default
        "speaker_lock": False,        # only answer the enrolled voice
        "unload_after_idle_s": 180,   # free the models again
    },
    "ui": {
        "auto_remembered": False,     # Auto was on when Jan was last used; set only by the switch in the window
        "theme": "dark",
        "show_events": True,
        "control_api": False,         # 127.0.0.1 HTTP/WS so other programs can drive it
        "control_port": 8790,
    },
    "agents": {
        # Coding agents are a specialist tool, not the default path. They are
        # launched only when asked for by name, or for real code / deep
        # reasoning work. Everything else goes through ordinary tools, which
        # are faster and cheaper. Enforced in the system prompt and by
        # launch_agent sitting at the EXEC tier (which asks first).
        "only_when_asked_or_code": True,
        "default": "claude",
    },
    "research": {"judge": ["jan-smart"]},      # who tries to break a finished answer
    "growth": {"daily": True, "minutes": 25},       # looks once a day for the one thing in its own code most worth improving; installs only on the owner's word
    "missions": {"enabled": True, "tick_seconds": 20, "default_deadline_hours": 12},
    "browser": {
        "light": True,                # Obscura for Jan's own computer; false = always the bigger browser
        "data_thinkers": ["ops"],     # picks the right list out of what a website holds
        "light_most_mb": 260,         # a new copy takes over when it has grown past this
        "channel": "chrome",          # the bigger browser, for what Obscura cannot do
        "show_in": "brave",           # where pages for the owner open; "" = the Windows default
        "computer_off_after_s": 240,  # Jan's own little computer switches off after this much quiet
    },
    "study": {"log_lessons": True},       # one line in the daily note after a lesson
    "memory": {
        "learn_facts": True,          # note plain statements about yourself
        "auto_trim": True,            # return idle pages to Windows
        "trim_after_idle_s": 120,     # how quiet it must be first
        "trim_every_s": 300,          # how often to look
    },
    "gui": {
        "low_memory": True,     # frugal switches for the embedded browser
        "js_heap_mb": 128,
        "hotkey": "ctrl+space",
        "start_minimised": False,
        "close_to_tray": True,
        "width": 1180,
        "height": 760,
        "always_on_top": False,
        "debug": False,               # opens WebView devtools
    },
    "ambient": {
        # Jan glancing at the screen and speaking up unprompted. OFF by default:
        # it screenshots the screen and sends it to a model, so it is never
        # switched on quietly. See assistant/ambient.py for the four gates that
        # stop it becoming noise.
        "enabled": False,
        "poll_seconds": 12,        # how often to consider looking
        "dwell_seconds": 25,       # the window must be still this long first
        "min_gap_seconds": 180,    # hard floor between remarks
    },
    "infra": {
        # Android phones used as servers, if there are any. `phones` and `phone_run` use these.
        "phones": [],               # their addresses, like 192.168.1.20
        "site": "",
    },
    "skills": {"enabled": True, "extra_dirs": [], "auto_load": 2},
    "instant": {"enabled": True},     # answer sums, dates and lookups with no model
    "scheduler": {"enabled": True, "routines": []},
    # Who builds videos, first to last (studio/makers.py). "" is the model chosen in Antigravity itself.
    "videos": {"makers": ["antigravity", "claude"], "antigravity_model": "", "planners": ["jan-video", "claude", "ops"]},
}


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    """Dotted-path access over the merged config tree."""

    def __init__(self, data: dict[str, Any]):
        self._d = data

    def get(self, path: str, default: Any = None) -> Any:
        cur: Any = self._d
        for part in path.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, path: str, value: Any, persist: bool = False) -> None:
        """Change a setting; with *persist* it is still there after a restart.

        Persisted values go to state/user.json, layered over config.yaml, so
        the hand-written file with its comments is never rewritten.
        """
        if persist:
            from .jsonstate import update
            update(overlay_file(self._d), lambda cur: {**(cur or {}), path: value}, {})
        parts = path.split(".")
        cur = self._d
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = value

    def path(self, key: str) -> Path:
        p = Path(str(self.get(f"paths.{key}")))
        return p

    @property
    def name(self) -> str:
        return str(self.get("identity.name", "Assistant"))

    def as_dict(self) -> dict:
        return self._d

    def save(self) -> None:
        if yaml is None:
            raise RuntimeError("pyyaml is not installed")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        (CONFIG_DIR / "config.yaml").write_text(
            yaml.safe_dump(self._d, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )


def overlay_file(data: dict) -> Path:
    """Beside the other saved state, not in config/: a rebuild replaces that folder."""
    return Path(str(data["paths"]["logs"])).parent / "state" / "user.json"



def load_config(preset: str | None = None) -> Config:
    data = copy.deepcopy(DEFAULTS)
    main = CONFIG_DIR / "config.yaml"
    if main.exists() and yaml is not None:
        data = _deep_merge(data, yaml.safe_load(main.read_text(encoding="utf-8")) or {})
    if preset:
        pf = CONFIG_DIR / "presets" / f"{preset}.yaml"
        if pf.exists() and yaml is not None:
            data = _deep_merge(data, yaml.safe_load(pf.read_text(encoding="utf-8")) or {})
    if overlay_file(data).exists():
        from .jsonstate import load
        over = Config(data)
        for path, value in (load(overlay_file(data), {}) or {}).items():
            # Approval switches never survive a restart by this route.
            if not str(path).startswith("permissions."):
                over.set(str(path), value)
        data = over.as_dict()
    _load_secrets()
    _load_secrets(keys_file(data))
    # Env overrides: ASSISTANT__BRAIN__MODEL=... -> brain.model
    for key, val in os.environ.items():
        if key.startswith("ASSISTANT__"):
            path = key[len("ASSISTANT__"):].lower().replace("__", ".")
            cfg = Config(data)
            cfg.set(path, _coerce(val))
            data = cfg.as_dict()
    return Config(data)


def _coerce(v: str) -> Any:
    low = v.strip().lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    if low == "ask":
        return "ask"
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def keys_file(data: dict) -> Path:
    """Keys pasted into the window. With the saved state, so a rebuild keeps them."""
    return overlay_file(data).with_name("secrets-models.env")


def save_key(data: dict, name: str, value: str) -> None:
    """Store one provider key (empty removes it) and use it from now on."""
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{2,60}", name) or any(c in value for c in "\r\n\0"):
        raise ValueError("that is not a usable key")
    f = keys_file(data)
    f.parent.mkdir(parents=True, exist_ok=True)
    old = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    keep = [ln for ln in old if not ln.startswith(name + "=")]
    if value:
        keep.append(f"{name}={value}")
        os.environ[name] = value
    else:
        os.environ.pop(name, None)
    tmp = f.with_suffix(".tmp")
    tmp.write_text("\n".join(keep) + "\n", encoding="utf-8")
    os.replace(tmp, f)


def _load_secrets(f: Path | None = None) -> None:
    """Read config/secrets.env into the environment if present."""
    f = f or CONFIG_DIR / "secrets.env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
