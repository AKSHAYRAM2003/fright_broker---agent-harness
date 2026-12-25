"""Every action the model can take goes through ToolRegistry.call: permission, argument check, rules, then effect."""
import json
from dataclasses import dataclass, field
from typing import Callable, Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from ..policy import approvals
from ..policy.limits import Limits
from ..policy.permissions import Permission, permission_for
from .schema import compact


class ToolError(Exception):
    """A rule said no. The message goes back to the model so it can correct itself."""


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass
class Proposal:
    """What the broker sees on an approval card, and exactly what will happen on approval."""
    facts: dict
    warnings: list[str] = field(default_factory=list)
    needs_override: bool = False


@dataclass
class Context:
    store: object
    load_id: str
    limits: Limits

    @property
    def load(self) -> dict:
        return self.store.load(self.load_id)


@dataclass
class Tool:
    name: str
    description: str
    args: type[Args]
    run: Callable  # AUTO: (ctx, args) -> dict. ASK: (ctx, args) -> Proposal
    execute: Optional[Callable] = None  # ASK only: (ctx, card) -> None, after the broker approves
    before: Optional[Callable] = None  # ASK only: (ctx, args) -> None. Checked when the card is requested, not while it is open
    by_app: bool = False  # put forward by the app itself. The model is not offered it and cannot call it
    stages: Optional[set] = None  # offered to the model only in these stages, to save tokens. The rules in `run` decide what is allowed
    outside: bool = False  # answered by another program: only looks things up, and may be slow


class ToolRegistry:
    def __init__(self, tools: list[Tool], limits: Limits):
        self.tools = {t.name: t for t in tools}
        self.limits = limits

    def schemas(self, status: Optional[str] = None) -> list[dict]:
        return [{"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.args.model_json_schema() if t.outside else compact(t.args.model_json_schema())}}
                for t in self.tools.values() if permission_for(t.name) != Permission.DENY and not t.by_app and (status is None or t.stages is None or status in t.stages)]

    def is_outside(self, name: str) -> bool:
        return name in self.tools and self.tools[name].outside

    def call(self, store, load_id: str, name: str, raw_args: str) -> dict:
        permission = permission_for(name)
        if name not in self.tools or permission == Permission.DENY or self.tools[name].by_app:
            result = {"ok": False, "error": f"There is no tool called {name}."}
        else:
            result = self._call(self.tools[name], permission, store, load_id, raw_args)
        store.event(load_id, "tool_called", tool=name, args=raw_args, ok=result["ok"], error=result.get("error"))
        return result

    def put_forward(self, store, load_id: str, name: str) -> dict:
        """The app asks the broker for something itself, through the same checks and the same kind of card."""
        if permission_for(name) != Permission.ASK:
            raise ValueError(f"{name} does not ask the broker.")
        return self._call(self.tools[name], Permission.ASK, store, load_id, "{}")

    def _call(self, tool: Tool, permission: Permission, store, load_id: str, raw_args: str) -> dict:
        try:
            args = tool.args.model_validate(json.loads(raw_args or "{}"))
            if tool.before:
                tool.before(Context(store, load_id, self.limits), args)
            out = tool.run(Context(store, load_id, self.limits), args)
        except json.JSONDecodeError:
            return {"ok": False, "error": "The arguments were not valid JSON."}
        except ValidationError as e:
            return {"ok": False, "error": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}
        except ToolError as e:
            return {"ok": False, "error": str(e)}
        if permission == Permission.ASK:
            return approvals.request(store, load_id, tool.name, args.model_dump(mode="json"), out)
        return {"ok": True, **out}

    def current_facts(self, store, load_id: str, name: str, args: dict) -> Optional[dict]:
        """The card's facts as they are right now, or None if the action is no longer possible."""
        tool = self.tools[name]
        try:
            return json.loads(json.dumps(tool.run(Context(store, load_id, self.limits), tool.args.model_validate(args)).facts))
        except ToolError:
            return None

    def why_not(self, store, load_id: str, name: str, args: dict) -> str:
        """Why an action on a card is no longer possible, or nothing if only its facts changed."""
        try:
            self.tools[name].run(Context(store, load_id, self.limits), self.tools[name].args.model_validate(args))
            return ""
        except ToolError as e:
            return f" {e}"

    def execute_approved(self, store, card: dict):
        self.tools[card["tool"]].execute(Context(store, card["load_id"], self.limits), card)
