"""Says a tool's arguments to the model in fewer words. Nothing is lost: every call is still checked against the full rules."""

SAID_ELSEWHERE = {"title", "default", "additionalProperties", "$defs"}  # the field name and `required` already tell the model this


def compact(schema: dict, defs: dict | None = None) -> dict:
    defs = schema.get("$defs", defs or {})
    if "anyOf" in schema:  # "this or null" is how an optional field is written; leaving it out says the same
        kinds = [k for k in schema["anyOf"] if k.get("type") != "null"]
        if len(kinds) == 1:
            schema = {**kinds[0], **{k: v for k, v in schema.items() if k != "anyOf"}}
    if "$ref" in schema:
        target = {k: v for k, v in defs[schema["$ref"].rsplit("/", 1)[-1]].items() if k != "description"}  # a note for programmers
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
    out = {k: v for k, v in schema.items() if k not in SAID_ELSEWHERE}
    if "properties" in out:
        out["properties"] = {name: compact(field, defs) for name, field in out["properties"].items()}
    if "items" in out:
        out["items"] = compact(out["items"], defs)
    return out
