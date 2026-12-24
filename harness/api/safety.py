"""The dashboard's safety addresses: the stop switch, today's AI use, and deleting a person's data."""
from fastapi import Depends, HTTPException

from ..memory import erase, stops


def add_routes(api, desk, person, owner, limits):
    """`desk`, `person` and `owner` come from the app, so the broker is chosen from the session here too."""

    @api.get("/safety")
    def safety(user=Depends(person)):
        with desk(user) as h:
            return {"paused": stops.paused(h.store), "used": stops.used_today(h.store), "limit": {"tokens": limits.tokens_per_day, "cost": limits.dollars_per_day},
                    "limit_reached": stops.limit_reached(h.store, limits),
                    "history": [{"seq": e["seq"], "at": e["at"], "by": e["data"].get("by"), "kind": e["kind"], "contact": e["data"].get("contact_id")} for e in stops.history(h.store)]}

    @api.post("/pause")
    def pause(user=Depends(person)):
        with desk(user, changes=True) as h:
            h.pause_all()
        return {"ok": True}

    @api.post("/resume")
    def resume(user=Depends(person)):
        with desk(user, changes=True) as h:
            h.resume_all()
        return {"ok": True}

    @api.get("/people")
    def people(user=Depends(owner)):
        with desk(user) as h:
            return erase.people(h.store)

    @api.delete("/people/{contact_id}")
    def delete_person(contact_id: str, user=Depends(owner)):
        """Saved here and carried out by the worker, usually within seconds."""
        with desk(user, changes=True) as h:
            if not erase.exists(h.store, contact_id):
                raise HTTPException(404, "There is no such person.")
            h.delete_person(contact_id)
        return {"ok": True}
