"""Knowing, checking and changing which model Jan is actually using.

A model name in a config file is a claim, not a fact. Jan spent a day
falling back to a 9router combo whose tool-calling was switched off, which
silently cost it every tool call it tried to make through that provider --
the kind of fault no amount of prompt tuning explains. These tools make the
claim checkable.
"""

from __future__ import annotations

import json

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _gateways(cfg) -> list[tuple[str, str]]:
    """(label, base_url) for every OpenAI-compatible endpoint configured."""
    out: list[tuple[str, str]] = []
    base = str(cfg.get("brain.base_url", "") or "")
    if base:
        out.append(("brain", base))
    for i, fb in enumerate(cfg.get("brain.fallbacks", []) or []):
        if isinstance(fb, dict) and fb.get("base_url"):
            out.append((f"fallback {i + 1}", str(fb["base_url"])))
    return out


async def _fetch_models(base_url: str, key: str = "") -> tuple[list[dict], str]:
    import httpx
    url = base_url.rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with _client(timeout=20.0, follow_redirects=True) as c:
            r = await c.get(url, headers=headers)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}"
        return (r.json().get("data") or []), ""
    except Exception as e:
        return [], str(e)


def register_models(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---- 1 -------------------------------------------------------------
    @reg.tool("list_models",
              "Every model the configured gateway actually offers right now, with what "
              "each one can do (tools, vision, context size). Use this before changing "
              "a model, so the name is one that exists.",
              _obj({"filter": STR, "tools_only": BOOL}), Tier.SAFE)
    async def list_models(filter: str = "", tools_only: bool = False) -> ToolResult:
        gws = _gateways(cfg)
        if not gws:
            return ToolResult(False, "no OpenAI-compatible gateway is configured.")
        out: list[str] = []
        for label, base in gws:
            models, err = await _fetch_models(base)
            if err:
                out.append(f"{label} ({base}): unreachable -- {err}")
                continue
            rows = []
            for m in models:
                mid = str(m.get("id", ""))
                caps = m.get("capabilities") or {}
                if filter and filter.lower() not in mid.lower():
                    continue
                if tools_only and not caps.get("tools"):
                    continue
                bits = []
                if caps.get("tools"):
                    bits.append("tools")
                if caps.get("vision"):
                    bits.append("vision")
                ctx_len = m.get("context_length")
                if ctx_len:
                    bits.append(f"{int(ctx_len) // 1000}k ctx")
                rows.append(f"  {mid}" + (f"  [{', '.join(bits)}]" if bits else ""))
            out.append(f"{label} ({base}): {len(rows)} model(s)")
            out.extend(rows[:60])
            if len(rows) > 60:
                out.append(f"  ... and {len(rows) - 60} more")
        return ToolResult(True, "\n".join(out))

    # ---- 2 -------------------------------------------------------------
    @reg.tool("check_models",
              "Check that every model named in the config actually exists on its gateway "
              "and can do what Jan needs of it. Catches a model that was renamed, removed, "
              "or that has tool-calling switched off -- which makes Jan look broken in a "
              "way nothing in its own logs explains.",
              _obj({}), Tier.SAFE)
    async def check_models() -> ToolResult:
        problems: list[str] = []
        notes: list[str] = []
        wanted: list[tuple[str, str, str]] = []   # (where, model, base_url)

        for i, fb in enumerate(cfg.get("brain.fallbacks", []) or []):
            if isinstance(fb, dict) and fb.get("base_url"):
                wanted.append((f"fallback {i + 1}", str(fb.get("model", "")),
                               str(fb["base_url"])))
        if str(cfg.get("brain.base_url", "") or ""):
            wanted.append(("brain", str(cfg.get("brain.model", "")),
                           str(cfg.get("brain.base_url"))))

        if not wanted:
            return ToolResult(True, "No gateway-backed model is configured; "
                                    "nothing to check. (Direct provider SDKs are "
                                    "validated when they are first called.)")

        for where, model, base in wanted:
            models, err = await _fetch_models(base)
            if err:
                notes.append(f"{where}: gateway {base} unreachable ({err}) -- "
                             f"cannot check {model!r}")
                continue
            by_id = {str(m.get("id")): m for m in models}
            if model not in by_id:
                near = [m for m in by_id if model.split("/")[-1][:8] in m][:3]
                problems.append(
                    f"{where}: {model!r} does not exist on {base}."
                    + (f" Close names: {', '.join(near)}" if near else ""))
                continue
            caps = by_id[model].get("capabilities") or {}
            if not caps.get("tools"):
                problems.append(
                    f"{where}: {model!r} exists but has TOOL CALLING DISABLED. "
                    f"Jan cannot act through it -- it will only talk.")
            else:
                bits = "tools" + (", vision" if caps.get("vision") else ", no vision")
                notes.append(f"{where}: {model!r} ok ({bits})")

        body = []
        if problems:
            body.append("PROBLEMS:")
            body += [f"  - {p}" for p in problems]
        if notes:
            body.append("" if problems else "")
            body.append("Checked:")
            body += [f"  - {n}" for n in notes]
        return ToolResult(not problems, "\n".join(x for x in body if x is not None))

    # ---- 3 -------------------------------------------------------------
    @reg.tool("which_model",
              "Which model answered, and which would answer next if it failed. Use when "
              "replies suddenly change in quality or speed.",
              _obj({}), Tier.SAFE)
    def which_model() -> ToolResult:
        lines = [f"primary:  {cfg.get('brain.provider')} / {cfg.get('brain.model')}"]
        base = cfg.get("brain.base_url", "")
        if base:
            lines.append(f"          via {base}")
        lines.append(f"vision:   {cfg.get('brain.vision_provider')} / "
                     f"{cfg.get('brain.vision_model')}")
        fbs = cfg.get("brain.fallbacks", []) or []
        if fbs:
            lines.append("fallbacks, in order:")
            for i, fb in enumerate(fbs, 1):
                if isinstance(fb, dict):
                    lines.append(f"  {i}. {fb.get('provider')} / {fb.get('model')}"
                                 + (f"  ({fb['base_url']})" if fb.get("base_url") else ""))
        last = getattr(ctx.assistant, "_last_provider_used", None)
        if last:
            lines.append(f"last reply came from: {last}")
        return ToolResult(True, "\n".join(lines))
