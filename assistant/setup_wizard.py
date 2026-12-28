"""First-run setup: name, provider, key, permissions.

Deliberately interactive and deliberately not scriptable with secrets on the
command line -- keys go into config/secrets.env, never into config.yaml and
never into a shell history.
"""

from __future__ import annotations

from pathlib import Path

PROVIDERS = [
    ("anthropic", "Claude (Anthropic)", "ANTHROPIC_API_KEY", "claude-sonnet-5"),
    ("openai", "OpenAI", "OPENAI_API_KEY", "gpt-5.1"),
    ("gemini", "Google Gemini", "GEMINI_API_KEY", "gemini-2.5-pro"),
    ("openrouter", "OpenRouter (many models, one key)", "OPENROUTER_API_KEY",
     "anthropic/claude-sonnet-5"),
    ("groq", "Groq (fast, cheap)", "GROQ_API_KEY", "llama-3.3-70b-versatile"),
    ("deepseek", "DeepSeek", "DEEPSEEK_API_KEY", "deepseek-chat"),
    ("ollama", "Ollama (local, free, no key)", "", "qwen2.5:7b"),
    ("custom", "Custom OpenAI-compatible gateway (e.g. your 9Router)", "CUSTOM_API_KEY", ""),
]


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return val or default


def run_setup() -> int:
    from .kernel.config import CONFIG_DIR, load_config

    print("\n" + "=" * 62)
    print("  Assistant setup")
    print("=" * 62)

    cfg = load_config()

    name = _ask("\nWhat should I be called", str(cfg.get("identity.name", "Assistant")))
    owner = _ask("What should I call you", str(cfg.get("identity.owner", "")))

    print("\nModel providers:")
    for i, (pid, label, env, model) in enumerate(PROVIDERS, 1):
        print(f"  {i}. {label}")
    choice = _ask("\nPick one (number)", "1")
    try:
        pid, label, env, default_model = PROVIDERS[int(choice) - 1]
    except (ValueError, IndexError):
        pid, label, env, default_model = PROVIDERS[0]

    model = _ask(f"Model id for {label}", default_model)
    base_url = ""
    if pid == "custom":
        base_url = _ask("Base URL (OpenAI-compatible)", "http://127.0.0.1:20128/v1")

    cfg.set("identity.name", name)
    cfg.set("identity.owner", owner)
    cfg.set("brain.provider", pid)
    cfg.set("brain.model", model)
    if base_url:
        cfg.set("brain.base_url", base_url)

    print("\nPermissions (you can change these any time in config/config.yaml):")
    for key, question in [("write_files", "Let me write files"),
                          ("run_commands", "Let me run shell commands"),
                          ("control_desktop", "Let me control mouse and keyboard"),
                          ("launch_agents", "Let me launch coding agents")]:
        ans = _ask(f"  {question}? (ask/yes/no)", "ask").lower()
        cfg.set(f"permissions.{key}", True if ans in ("yes", "y") else
                                      (False if ans in ("no", "n") else "ask"))

    cfg.save()
    print(f"\nWrote {CONFIG_DIR / 'config.yaml'}")

    if env:
        key = _ask(f"\nPaste your {env} (leave blank to add later)")
        if key:
            sec = CONFIG_DIR / "secrets.env"
            existing = sec.read_text(encoding="utf-8") if sec.exists() else ""
            if env not in existing:
                with sec.open("a", encoding="utf-8") as fh:
                    fh.write(f"{env}={key}\n")
            print(f"Saved to {sec} (git-ignored). Never paste this into a chat.")
        else:
            print(f"Add it later: echo {env}=... >> {CONFIG_DIR / 'secrets.env'}")

    print("\nNext:")
    print("  python -m assistant bootstrap    build your starter vault")
    print("  python -m assistant doctor       check everything")
    print("  python -m assistant              start\n")
    return 0
