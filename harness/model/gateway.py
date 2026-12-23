"""Any OpenAI-compatible gateway: OpenRouter, Experiential Labs and others. Chosen by settings, not code."""
import os
from typing import Mapping
from urllib.parse import urlparse

import openai

from .base import ModelError, Reply

MAX_REPLY_TOKENS = 8000


def settings_from_env(env: Mapping[str, str] = os.environ) -> dict:
    missing = [k for k in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL_NAME") if not env.get(k)]
    if missing:
        raise ValueError(f"Set {', '.join(missing)} in .env (see .env.example).")
    url = urlparse(env["MODEL_BASE_URL"])
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("MODEL_BASE_URL must start with https.")
    return {"base_url": env["MODEL_BASE_URL"], "api_key": env["MODEL_API_KEY"], "name": env["MODEL_NAME"],
            "openrouter": url.hostname == "openrouter.ai"}


class GatewayModel:
    def __init__(self, base_url: str, api_key: str, name: str, openrouter: bool = False, max_retries: int = 2):
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key, max_retries=max_retries, timeout=120)
        self.name = name
        # Only OpenRouter understands this: use providers that support tools and do not store or train on the data.
        self.extra = {"provider": {"require_parameters": True, "data_collection": "deny"}} if openrouter else None

    def complete(self, messages: list[dict], tools: list[dict]) -> Reply:
        try:
            r = self.client.chat.completions.create(model=self.name, messages=messages, max_tokens=MAX_REPLY_TOKENS, extra_body=self.extra,
                                                    **({"tools": tools} if tools else {}))
        except openai.APIStatusError as e:
            raise ModelError(f"The model gateway answered with error {e.status_code}.") from e
        except openai.APIError as e:
            raise ModelError("The model gateway could not be reached.") from e
        if not getattr(r, "choices", None):
            raise ModelError("The model gateway returned no answer.")
        choice = r.choices[0]
        if choice.finish_reason not in ("stop", "tool_calls"):
            raise ModelError(f"The model's answer was not complete ({choice.finish_reason}).")
        message = choice.message.model_dump(exclude_none=True)
        message.setdefault("content", None)
        tokens = r.usage.total_tokens if r.usage else sum(len(str(m)) for m in messages) // 3
        return Reply(message, tokens)
