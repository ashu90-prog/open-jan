"""Free model providers Jan can run on, as data.

Checked on 2026-12-23: every address answered, and each keyless one was asked to
call a tool. Left out on purpose: GitHub Models (shut down 30 July 2026), Cerebras
(now a 30-day trial that needs a card) and Mistral (free keys return 402).

`logs` marks services that say prompts may be stored or used. Those are never
used on their own: the owner switches them on. Models are tried in order, so a
model that hit its limit hands over to the next.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Free:
    id: str
    name: str
    base: str
    models: tuple[str, ...]
    limits: str
    key: str = ""             # environment name; "" = works without one
    signup: str = ""
    note: str = ""
    logs: bool = False
    vision: tuple[str, ...] = ()
    account: str = ""         # a second value the address needs, e.g. an account id
    max_chars: int = 0        # longest prompt taken; 0 = the usual


FREE: dict[str, Free] = {f.id: f for f in (
    Free("ovh", "OVHcloud AI Endpoints", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
         ("Qwen3.8-27B",),
         "2 requests a minute and 1,000 characters each, no account", max_chars=1000,
         note="Hosted in the EU. Too small for Jan's real work: only used for tiny questions.",
         vision=("Qwen3.8-27B",)),
    Free("kilo", "Kilo Gateway", "https://api.kilo.ai/api/gateway",
         ("nvidia/nemotron-3.5-lightning:free", "kilo-auto/free", "nvidia/nemotron-3-ultra-550b-a55b:free",
          "upstage/solar-mini-4-5-free"),
         "200 requests an hour, no account", logs=True, note="Prompts may be logged by the model's host.",
         vision=("nvidia/nemotron-3.5-super-vl:free",)),
    Free("pollinations", "Pollinations", "https://text.pollinations.ai/openai", ("openai-fast",),
         "Slow and shared, no account", logs=True, note="About 8 seconds a reply. A last resort."),
    Free("aihorde", "AI Horde", "https://oai.aihorde.net/v1", ("koboldcpp/Qwen3.5-4B",),
         "Run by volunteers, no account", logs=True, note="Small models on strangers' PCs. Chat only, nothing private."),
    Free("groq", "Groq", "https://api.groq.com/openai/v1",
         ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"),
         "100 requests a day and 10 a minute for each model, no card", "GROQ_API_KEY", "https://console.groq.com/keys",
         "The fastest replies.", vision=("qwen/qwen3.8-27b",)),
    Free("nvidia", "NVIDIA NIM", "https://integrate.api.nvidia.com/v1",
         ("nvidia/nemotron-3-ultra-550b-a55b",), "Varies by model, no card", "NVIDIA_API_KEY",
         "https://build.nvidia.com", "Large models. For trying things out, not for private data.", logs=True),
    Free("zai", "Z.ai (GLM)", "https://api.z.ai/api/paas/v4", ("glm-4.7-flash",),
         "One request at a time, no daily limit published, no card", "ZAI_API_KEY",
         "https://z.ai/manage-apikey/apikey-list", "Good at tools. Hosted by a Chinese company."),
    Free("cohere", "Cohere", "https://api.cohere.ai/compatibility/v1", ("command-a-03-2025", "command-r7b-12-2024"),
         "1,000 requests a month, no card", "COHERE_API_KEY", "https://dashboard.cohere.com/api-keys",
         "Non-commercial use only."),
    Free("cloudflare", "Cloudflare Workers AI", "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1",
         ("@cf/openai/gpt-oss-120b", "@cf/google/gemma-4-26b-a4b-it", "@cf/zai-org/glm-4.7-flash"),
         "10,000 neurons a day, roughly 150 to 400 replies, no card", "CLOUDFLARE_AI_KEY",
         "https://dash.cloudflare.com/profile/api-tokens", "Needs a token with Workers AI rights and your account ID.",
         account="CLOUDFLARE_ACCOUNT_ID"),
    Free("sambanova", "SambaNova", "https://api.sambanova.ai/v1", ("gpt-oss-120b", "gemma-4-31B-it", "GLM-5.3"),
         "About 20 requests a day for each model", "SAMBANOVA_API_KEY", "https://cloud.sambanova.ai/apis",
         "Small daily limit. Its own pages disagree on whether a payment method is needed."),
    Free("huggingface", "Hugging Face", "https://router.huggingface.co/v1",
         ("Qwen/Qwen4-35B-A3B", "deepseek-ai/DeepSeek-V4.1-Flash-1214"),
         "A small free credit each month", "HF_TOKEN", "https://huggingface.co/settings/tokens",
         "Over 100 models behind one key."),
    Free("vaaya", "Vaaya", "https://vaaya.ai/api/llm/v1",
         ("deepseek/deepseek-v4.1-flash:free", "openai/gpt-oss-120b:free", "google/gemma-4-26b-a4b-it:free"),
         "200,000 tokens a day, 30 requests a minute, no card", "VAAYA_API_KEY", "https://vaaya.ai",
         "Needs a GitHub account at least 90 days old."),
    Free("clod", "CLoD", "https://api.clod.io/v1", ("clod/gemma-4-31b-it", "clod/qwen3p5-9b"),
         "50 requests a day, no card", "CLOD_API_KEY", "https://clod.io", "Replies are capped at 2,000 tokens."),
    Free("gonka", "Gonka Broker", "https://proxy.gonkabroker.com/v1",
         ("deepseek-ai/DeepSeek-V4-Flash-0731", "zai-org/GLM-5.3-Flash", "MiniMaxAI/MiniMax-M2.7"),
         "About 1 million tokens a month, no card", "GONKA_API_KEY", "https://gonkabroker.com",
         "Needs a phone number to sign up."),
    Free("runcrate", "Runcrate", "https://api.runcrate.ai/v1",
         ("deepseek-ai/DeepSeek-V4.1-Flash", "zai-org/GLM-5.3-Flash", "openai/gpt-oss-120b"),
         "A weekly allowance, no card with a GitHub sign-in", "RUNCRATE_API_KEY", "https://runcrate.ai",
         "Needs a GitHub account at least 30 days old."),
    Free("sarvam", "Sarvam AI", "https://api.sarvam.ai/v1", ("sarvam-105b",),
         "Rs 100 of credit once, does not expire", "SARVAM_API_KEY", "https://dashboard.sarvam.ai",
         "Indian, and the best choice for Hindi and other Indian languages."),
)}


def routes(cfg) -> list[tuple[str, str, bool]]:
    """(provider, model, vision) for everything usable right now, best first."""
    import os
    off, on = set(cfg.get("brain.free_off") or []), set(cfg.get("brain.free_on") or [])
    keyed, open_, logged = [], [], []
    for f in FREE.values():
        if f.id in off or (f.key and not os.getenv(f.key)) or (f.account and not os.getenv(f.account)):
            continue
        if f.logs and f.id not in on:
            continue
        (logged if f.logs else keyed if f.key else open_).extend((f.id, m, m in f.vision) for m in f.models)
    return keyed + open_ + logged
