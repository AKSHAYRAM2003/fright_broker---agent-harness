"""Talks to any provider in providers.py through the OpenAI-compatible chat API."""
import base64
import time
from pathlib import Path

import openai

from .base import Media, ModelError, Reading, Reply, Usage
from .providers import Provider

MAX_REPLY_TOKENS = 8000
PROMPTS = Path(__file__).parent.parent / "prompts"
READ = {"image": (PROMPTS / "read_image.md").read_text(encoding="utf-8"), "voice": (PROMPTS / "read_voice.md").read_text(encoding="utf-8")}
AUDIO_FORMATS = {"audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/aac": "aac", "audio/wav": "wav", "audio/x-wav": "wav"}
_REASONING = {"reasoning", "reasoning_details", "reasoning_content"}


_STANDARD = {"role", "content", "tool_calls", "tool_call_id"}
_WHY = {401: " The key was not accepted.", 402: " The account needs credits or a card check.", 403: " This key is not allowed to use this model.",
        404: " There is no such model.", 429: " It is busy or a limit was reached."}


def clean(messages: list[dict], model: str, only_standard_fields: bool = False) -> list[dict]:
    """Our own notes stay here, and one model's private reasoning is never replayed to another."""
    if only_standard_fields:
        kept = [{k: v for k, v in m.items() if k in _STANDARD} for m in messages]
    else:
        kept = [{k: v for k, v in m.items() if k != "_model" and (k not in _REASONING or m.get("_model", model) == model)} for m in messages]
    # An answer that held only reasoning is now empty, and providers refuse empty messages.
    return [m for m in kept if m["role"] != "assistant" or any(v for k, v in m.items() if k != "role")]


class GatewayModel:
    def __init__(self, provider: Provider, api_key: str, model: str, max_retries: int = 2):
        self.client = openai.OpenAI(base_url=provider.url, api_key=api_key, max_retries=max_retries, timeout=60)
        self.provider, self.model, self.name = provider, model, f"{provider.name}:{model}"

    def complete(self, messages: list[dict], tools: list[dict]) -> Reply:
        choice, usage = self._ask(clean(messages, self.name, self.provider.only_standard_fields), **({"tools": tools} if tools else {}))
        message = choice.message.model_dump(exclude_none=True)
        message.setdefault("content", None)
        return Reply({**message, "_model": self.name}, **usage)

    def read(self, media: Media, attempt: int = 0) -> Reading:
        data, mime = base64.b64encode(media.content).decode(), media.mime.split(";")[0].strip().lower()
        part = {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}} if media.kind == "image" else \
            {"type": "input_audio", "input_audio": {"data": data, "format": AUDIO_FORMATS[mime]}}
        choice, usage = self._ask([{"role": "system", "content": READ[media.kind]}, {"role": "user", "content": [part]}])
        text = (choice.message.content or "").strip()
        if not text:
            raise ModelError("The model gave an empty reading.", wasted=[Usage(**usage)])
        return Reading(text, **usage)

    def _ask(self, messages: list[dict], **options):
        started = time.monotonic()
        try:
            r = self.client.chat.completions.create(model=self.model, messages=messages, max_tokens=MAX_REPLY_TOKENS, extra_body=self.provider.extra, **options)
        except openai.APIStatusError as e:
            raise ModelError(f"The model gateway answered with error {e.status_code}.{_WHY.get(e.status_code, '')}") from e
        except openai.APIError as e:
            raise ModelError("The model gateway could not be reached.") from e
        if not getattr(r, "choices", None):
            raise ModelError("The model gateway returned no answer.")
        choice = r.choices[0]
        u, details, wrote = r.usage, getattr(r.usage, "prompt_tokens_details", None), getattr(r.usage, "completion_tokens_details", None)
        usage = {"tokens": u.total_tokens if u else sum(len(str(m)) for m in messages) // 3, "model": self.name, "cost": getattr(u, "cost", None),
                 "cached": getattr(details, "cached_tokens", None) or 0, "written": getattr(u, "completion_tokens", None) or 0,
                 "reasoning": getattr(wrote, "reasoning_tokens", None) or 0, "seconds": time.monotonic() - started}
        if choice.finish_reason not in ("stop", "tool_calls"):
            raise ModelError(f"The model's answer was not complete ({choice.finish_reason}).", wasted=[Usage(**usage)])
        return choice, usage
