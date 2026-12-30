"""The AI providers we can use. Each is one entry in PROVIDERS and one key in .env.

- Stop using one: `python -m harness.keys remove <name>`. Its models are skipped and the rest carry on.
- Delete one for good: remove its entry here. Nothing else mentions it.
- Add one: any service with an OpenAI-compatible chat API needs only an entry.

Models are written as provider:model, for example openrouter:anthropic/claude-sonnet-5.6 or experiential:claude-sonnet-5.6.
"""
import json
from dataclasses import dataclass
from typing import Callable, Mapping, Optional
from urllib.parse import quote
from urllib.request import urlopen


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    key: str  # the setting that holds its key
    key_starts: str = ""
    extra: Optional[dict] = None  # sent with every request
    only_standard_fields: bool = False  # it refuses message fields that OpenAI does not define
    account_url: Optional[str] = None  # free check that a key works
    test_only: bool = False  # nobody promises that messages are not kept or trained on, so never for real people
    price: Callable[[str], Optional[float]] = lambda model: None  # input dollars per token, from its public list


def _get(url: str):
    with urlopen(url, timeout=20) as r:
        return json.load(r)


def _openrouter_price(model: str) -> Optional[float]:
    return next((float(m["pricing"]["prompt"]) for m in _get("https://openrouter.ai/api/v1/models")["data"] if m["id"] == model), None)


def _experiential_price(model: str) -> Optional[float]:
    found = _get(f"https://api.experientiallabs.ai/api/models/{quote(model, safe='')}")
    prices = [p["input_nano_usd_per_million"] for p in found["providers"] if p["status"] == "active" and p["input_nano_usd_per_million"]]
    return max(prices) / 1e15 if prices else None


PROVIDERS = {p.name: p for p in (
    # Ask only for hosts that support tools and do not store or train on the data.
    Provider("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "sk-or-",
             extra={"provider": {"require_parameters": True, "data_collection": "deny"}},
             account_url="https://openrouter.ai/api/v1/key", price=_openrouter_price),
    # Data rules are account settings there: turn on "no training", and zero retention if your plan has it.
    Provider("experiential", "https://api.experientiallabs.ai/v1", "EXPERIENTIAL_API_KEY", "xpl_", only_standard_fields=True,
             account_url="https://api.experientiallabs.ai/api/v1/key", price=_experiential_price),
    # FreeLLMAPI, a program on this computer that passes requests on to many free services, each with its own rules about data.
    Provider("freellm", "http://127.0.0.1:3002/v1", "FREELLM_API_KEY", "freellmapi-", only_standard_fields=True, test_only=True,
             account_url="http://127.0.0.1:3002/v1/models", price=lambda model: 0.0),
)}


def split(name: str) -> tuple[Provider, str]:
    """'openrouter:a/b:free' -> (OpenRouter, 'a/b:free')"""
    provider, _, model = name.partition(":")
    if provider not in PROVIDERS or not model:
        raise ValueError(f"Say which provider {name} is from, for example {' or '.join(f'{p}:{name}' for p in PROVIDERS)}.")
    return PROVIDERS[provider], model


def names(env: Mapping[str, str], setting: str) -> list[str]:
    return list(dict.fromkeys(n.strip() for n in (env.get(setting) or "").split(",") if n.strip()))
