"""The dashboard's API. Every request is tied to the signed-in person's own broker, and every change carries their name."""
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..backup import refuse_unfinished
from ..channels.simulated import SimulatedWhatsApp
from ..memory.directory import add_transporter, edit_transporter
from ..memory.lock import only_one
from ..memory.store import Store
from ..policy.approvals import ApprovalError
from ..policy.limits import Limits
from ..runtime import trips
from ..runtime.harness import Harness
from . import delivery, system, views
from .accounts import ADDRESS_TRIES, DEMO_TRIES, Accounts, CodeNeeded, TooManyTries
from .safety import add_routes
from .whatsapp import HOOK, MAX_HOOK, Connections, add_webhook
from .whatsapp import add_routes as add_whatsapp
from .worker import Workers

COOKIE = "hf_session"
MAX_BODY = 64 * 1024
Short, Long = Field(max_length=120), Field(min_length=1, max_length=2000)


class SignUp(BaseModel):
    business: str = Short
    name: str = Short
    email: str = Short
    password: str = Field(max_length=200)
    invite: str = Field("", max_length=120)


class Login(BaseModel):
    email: str = Short
    password: str = Field(max_length=200)
    remember: bool = False
    code: str = Field("", max_length=40)


class NewPerson(BaseModel):
    name: str = Short
    email: str = Short


class NewPassword(BaseModel):
    token: str = Field(max_length=120)
    password: str = Field(max_length=200)


class ChangePassword(BaseModel):
    old: str = Field(max_length=200)
    new: str = Field(max_length=200)


class Password(BaseModel):
    password: str = Field(max_length=200)


class Token(BaseModel):
    token: str = Field(max_length=120)


class Code(BaseModel):
    code: str = Field(max_length=40)


class Email(BaseModel):
    email: str = Short


class Demo(Email):
    name: str = Field("", max_length=120)
    company: str = Field("", max_length=120)


class Decision(BaseModel):
    approve: bool
    override: bool = False
    note: str = Field("", max_length=500)


class Text(BaseModel):
    text: str = Long


class Note(BaseModel):
    note: str = Field("", max_length=500)


class Place(BaseModel):
    load_id: str = Short


class TripEdit(BaseModel):
    """Dates are YYYY-MM-DD. Fields left out stay as they are."""
    model_config = {"extra": "forbid"}
    vehicle_number: str = Field("", max_length=20)
    driver_name: str = Field("", max_length=40)
    driver_phone: str = Field("", max_length=20)
    fitness: str = Field("", max_length=10)
    insurance: str = Field("", max_length=10)
    permit: str = Field("", max_length=10)
    puc: str = Field("", max_length=10)
    licence: str = Field("", max_length=10)
    expected_delivery: str = Field("", max_length=10)


class TripStage(BaseModel):
    stage: Literal["loaded", "on_the_way", "delivered"]


class TransporterEdit(BaseModel):
    name: str = Short
    contact: str = Field("", max_length=120)
    lanes: list[str] = Field(max_length=50)
    active: bool = True


class NewTransporter(TransporterEdit):
    phone: str = Field(max_length=30)


class Simulated(BaseModel):
    phone: str = Field(max_length=30)
    name: str = Field("", max_length=120)
    text: str = Long


def create_app(data: Path, model_factory, clock=lambda: datetime.now(timezone.utc), channel=None, limits: Limits = Limits(), practice: bool = False,
               tools=(), tool_problems=(), vault=None, backups=None, errors=None, whatsapp=None, mail=None, site="", demo_to="") -> FastAPI:
    """WhatsApp is simulated for a broker until they connect their own number. `whatsapp` is our app at Meta; without it nobody can.

    `mail(to, subject, text)` sends an email, with links to `site`. Without it, passwords are reset by the owner or from the command line."""
    data, channel = Path(data), channel or SimulatedWhatsApp()
    accounts = Accounts(data / "accounts.db", clock, open_sign_up=practice, vault=vault)
    connections = Connections(accounts, whatsapp, vault, channel)
    workers = Workers(data / "brokers", lambda store: Harness(store, model_factory(), channel, clock, limits, tools, tool_problems), clock, vault, connections.channel)

    @asynccontextmanager
    async def lifespan(app):
        with only_one(data / "service"):  # so a restore cannot run now, even before there is any broker
            refuse_unfinished(data)
            try:
                for broker_id in accounts.brokers():
                    workers.start(broker_id)
                if errors:
                    errors.start()
                if backups:
                    backups.start()
                yield
            finally:
                if backups:
                    backups.stop()
                if errors:
                    errors.stop()
                workers.stop()

    app = FastAPI(title="HappyFreight", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.workers = workers
    api = APIRouter(prefix="/api")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Another website can make a browser send a request, but cannot add this header to it.
        from_meta = request.url.path == HOOK  # checked by its signature instead
        if not from_meta and request.method not in ("GET", "HEAD") and request.headers.get("x-happyfreight") != "1":
            return JSONResponse({"detail": "This request did not come from the dashboard."}, 403)
        size = request.headers.get("content-length", "0")
        if "transfer-encoding" in request.headers or not size.isdigit() or int(size) > (MAX_HOOK if from_meta else MAX_BODY):
            return JSONResponse({"detail": "That is too large."}, 413)
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
        return response

    @app.exception_handler(ApprovalError)
    def refused(_, e):
        return JSONResponse({"detail": str(e)}, 409)

    @app.exception_handler(ValueError)
    def not_valid(_, e):
        return JSONResponse({"detail": str(e)}, 400)

    @app.exception_handler(TooManyTries)
    def slow_down(_, e):
        return JSONResponse({"detail": str(e)}, 429)

    def address(request: Request) -> str:
        """Where the request comes from. The last entry is written by our own proxy; anything before it can be made up."""
        return request.headers.get("x-forwarded-for", "").rpartition(",")[2].strip() or (request.client.host if request.client else "")

    def person(hf_session: str | None = Cookie(None)) -> dict:
        user = accounts.user(hf_session)
        if not user:
            raise HTTPException(401, "Please sign in.")
        return user

    def owner(user: dict = Depends(person)) -> dict:
        if user["role"] != "owner":
            raise HTTPException(403, "Only the owner can do this.")
        return user

    @contextmanager
    def desk(user: dict, load_id: str | None = None, changes: bool = False):
        """This person's own database. The worker is woken after a change."""
        store = Store(workers.path(user["broker_id"]), clock, actor=user, vault=vault)
        try:
            if load_id and not store.load(load_id):
                raise HTTPException(404, "There is no such load.")
            yield Harness(store, None, None, clock, limits, worker=False)
        finally:
            store.close()
        if changes:
            workers.running[user["broker_id"]].wake()

    def signed_in(request: Request, response: Response, user_id: str, remember: bool):
        token, lasts = accounts.start_session(user_id, remember)
        response.set_cookie(COOKIE, token, max_age=int(lasts.total_seconds()) if remember else None, httponly=True, samesite="strict", secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https", path="/")

    # --- signing in -----------------------------------------------------
    @api.get("/health")
    def health():
        return {"ok": all(not w.trouble() for w in workers.all()), "invite_needed": not practice}

    @api.get("/status")
    def status():
        """For an outside monitor: 200 when all is well, 503 when somebody should look. What is wrong is told only to the owner, on the dashboard."""
        ok = all(not w.trouble() for w in workers.all()) and not system.problems(data, backups)
        return JSONResponse({"ok": ok}, 200 if ok else 503)

    @api.post("/signup")
    def sign_up(b: SignUp, request: Request, response: Response, later: BackgroundTasks):
        this_try = accounts.count("signup", address(request), ADDRESS_TRIES)
        user = accounts.sign_up(b.business, b.name, b.email, b.password, b.invite)
        accounts.uncount(this_try)
        if mail:
            later.add_task(mail, user["email"], "Confirm your email for HappyFreight",
                           f"Welcome to HappyFreight, {user['name']}.\n\nOpen this link to confirm your email:\n{site}/confirm#{accounts.new_link('confirm', user['id'])}\n\nIt works for 7 days. If you did not sign up, ignore this email.")
        workers.start(user["broker_id"])
        signed_in(request, response, user["id"], False)
        return {"ok": True}

    @api.post("/login")
    def login(b: Login, request: Request, response: Response):
        this_try = accounts.count("login", address(request), ADDRESS_TRIES)
        try:
            user = accounts.sign_in(b.email, b.password, b.code)
        except CodeNeeded:
            return {"ok": False, "code_needed": True}
        if not user:
            raise HTTPException(401, "That code is not right. It may be used already; wait for the next one." if b.code else "The email or password is not right.")
        accounts.uncount(this_try)
        signed_in(request, response, user["id"], b.remember)
        return {"ok": True}

    @api.post("/logout")
    def logout(response: Response, hf_session: str | None = Cookie(None)):
        accounts.end_session(hf_session)
        response.delete_cookie(COOKIE, path="/")
        return {"ok": True}

    @api.get("/me")
    def me(user=Depends(person)):
        return {k: user[k] for k in ("id", "name", "email", "role", "business")} | {"two_step": bool(user["two_step"]), "email_confirmed": bool(user["email_confirmed"]) or not mail}

    # --- passwords and the second step ------------------------------------
    @api.post("/password")
    def set_password(b: NewPassword):
        accounts.set_password(b.token, b.password)
        return {"ok": True}

    @api.post("/password/forgot")
    def forgot(b: Email, request: Request, later: BackgroundTasks):
        """The same answer for everyone, at the same speed, so it does not reveal who has an account."""
        accounts.count("forgot", address(request), ADDRESS_TRIES)

        def write():
            if found := accounts.forgotten(b.email):
                mail(found[0], "Choose a new HappyFreight password",
                     f"Open this link to choose a new password:\n{site}/password#{found[1]}\n\nIt works once, for one hour. If you did not ask for it, ignore this email; your password stays the same.")
        if mail:
            later.add_task(write)
        return {"ok": True, "mail": bool(mail)}

    @api.post("/confirm")
    def confirm(b: Token):
        accounts.confirm(b.token)
        return {"ok": True}

    @api.post("/password/change")
    def change_password(b: ChangePassword, user=Depends(person), hf_session: str | None = Cookie(None)):
        accounts.change_password(user, b.old, b.new, hf_session)
        return {"ok": True}

    @api.post("/two-step/start")
    def start_two_step(b: Password, user=Depends(person)):
        return accounts.start_two_step(user, b.password)

    @api.post("/two-step/on")
    def two_step_on(b: Code, user=Depends(person)):
        return {"recovery": accounts.turn_on_two_step(user["id"], b.code)}

    @api.post("/two-step/off")
    def two_step_off(b: Password, user=Depends(person)):
        accounts.must_be(user, b.password)
        accounts.turn_off_two_step(user["email"])
        return {"ok": True}

    @api.post("/demo")
    def ask_for_demo(b: Demo, request: Request, later: BackgroundTasks):
        """From the public website."""
        accounts.count("demo", address(request), DEMO_TRIES)
        accounts.add_demo(b.email, b.name, b.company)
        if mail and demo_to:
            later.add_task(mail, demo_to, "Somebody asked for a HappyFreight demo", f"Email: {b.email}\nName: {b.name}\nBusiness: {b.company}")
        return {"ok": True}

    @api.get("/team")
    def team(user=Depends(person)):
        return accounts.people(user["broker_id"])

    @api.post("/team")
    def add_person(b: NewPerson, user=Depends(owner)):
        """Returns a link for them to choose a password. The owner passes it on; the part after # never reaches a server's logs."""
        made = accounts.add_person(user["broker_id"], b.name, b.email)
        return {"id": made["id"], "path": f"/password#{accounts.new_link('join', made['id'])}"}

    @api.post("/team/{user_id}/link")
    def link_for_person(user_id: str, user=Depends(owner)):
        token = accounts.team_link(user["broker_id"], user_id)
        if not token:
            raise HTTPException(404, "There is no such dispatcher.")
        return {"path": f"/password#{token}"}

    @api.delete("/team/{user_id}")
    def remove_person(user_id: str, user=Depends(owner)):
        if user_id == user["id"]:
            raise ValueError("You cannot remove yourself.")
        if not accounts.remove_person(user["broker_id"], user_id):
            raise HTTPException(404, "There is no such person.")
        return {"ok": True}

    # --- the broker's work ----------------------------------------------
    @api.get("/desk")
    def show_desk(user=Depends(person)):
        problem = workers.running[user["broker_id"]].trouble()
        with desk(user) as h:
            return views.desk(h, {"practice": practice, "running": not problem, "problem": problem, "whatsapp": connections.state(user["broker_id"])}) | {"system": system.problems(data, backups) if user["role"] == "owner" else []}

    @api.get("/loads/{load_id}")
    def show_load(load_id: str, user=Depends(person)):
        with desk(user, load_id) as h:
            return views.one_load(h, load_id)

    @api.post("/approvals/{approval_id}/decision")
    def decide(approval_id: str, b: Decision, user=Depends(person)):
        with desk(user, changes=True) as h:
            h.decide(approval_id, b.approve, b.override, b.note)
        return {"ok": True}

    @api.post("/loads/{load_id}/tell")
    def tell(load_id: str, b: Text, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            h.tell_agent(load_id, b.text)
        return {"ok": True}

    @api.post("/loads/{load_id}/resume")
    def resume(load_id: str, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            h.resume_load(load_id)
        return {"ok": True}

    @api.post("/loads/{load_id}/cancel")
    def cancel(load_id: str, b: Note = Note(), user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            h.cancel_load(load_id, b.note)
        return {"ok": True}

    @api.post("/loads/{load_id}/trip")
    def change_trip(load_id: str, b: TripEdit, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            trips.save_details(h, load_id, b.model_dump())
        return {"ok": True}

    @api.post("/loads/{load_id}/stage")
    def change_stage(load_id: str, b: TripStage, user=Depends(person)):
        with desk(user, load_id, changes=True) as h:
            trips.set_stage(h, load_id, b.stage)
        return {"ok": True}

    @api.post("/alerts/{seq}/close")
    def close_alert(seq: int, user=Depends(person)):
        with desk(user) as h:
            if not h.close_alert(seq):
                raise HTTPException(404, "That alert is already closed.")
        return {"ok": True}

    @api.get("/messages")
    def messages(user=Depends(person)):
        with desk(user) as h:
            return views.feed(h.store)

    @api.post("/messages/{message_id}/place")
    def place(message_id: str, b: Place, user=Depends(person)):
        with desk(user, b.load_id, changes=True) as h:
            h.place_message(message_id, b.load_id)
        return {"ok": True}

    @api.get("/media/{message_id}")
    def media(message_id: str, user=Depends(person)):
        with desk(user) as h:
            found = h.store.media(message_id)
        if not found or not found["content"]:
            raise HTTPException(404, "There is no such file.")
        kind = found["mime"].partition(";")[0]
        if not kind.startswith(("image/", "audio/")) or "svg" in kind:
            raise HTTPException(415, "This kind of file cannot be shown.")
        return Response(found["content"], media_type=kind, headers={"Content-Security-Policy": "default-src 'none'; sandbox"})

    @api.get("/transporters")
    def transporters(user=Depends(person)):
        with desk(user) as h:
            return h.store.rows("SELECT id, business_name, contact_name, phone, lanes, verified AS active FROM contacts WHERE kind='transporter' AND deleted_at IS NULL ORDER BY rowid")

    @api.post("/transporters")
    def new_transporter(b: NewTransporter, user=Depends(person)):
        with desk(user) as h:
            return {"id": add_transporter(h.store, b.phone, b.name, b.lanes, b.contact)}

    @api.patch("/transporters/{transporter_id}")
    def change_transporter(transporter_id: str, b: TransporterEdit, user=Depends(person)):
        with desk(user) as h:
            if not edit_transporter(h.store, transporter_id, b.name, b.lanes, b.contact, b.active):
                raise HTTPException(404, "There is no such transporter.")
        return {"ok": True}

    @api.get("/notes")
    def notes(user=Depends(person)):
        with desk(user) as h:
            return h.notes()

    @api.post("/notes")
    def add_note(b: Text, user=Depends(person)):
        with desk(user) as h:
            return {"id": h.add_note(b.text)}

    @api.delete("/notes/{note_id}")
    def remove_note(note_id: str, user=Depends(person)):
        with desk(user) as h:
            h.remove_note(note_id)
        return {"ok": True}

    @api.post("/simulate")
    def simulate(b: Simulated, user=Depends(person)):
        """Pretend a shipper or transporter wrote on WhatsApp."""
        if connections.ever(user["broker_id"]):
            raise HTTPException(409, "You use a real WhatsApp number, so messages cannot be made up here.")
        with desk(user, changes=True) as h:
            if len("".join(c for c in b.phone if c.isdigit())) < 10:
                raise ValueError("Give a full phone number.")
            return {"load_id": h.receive(b.phone, b.text, name=b.name.strip() or None)}

    add_routes(api, desk, person, owner, limits)
    delivery.add_routes(api, desk, person, limits, practice)
    system.add_routes(api, owner, data, backups, errors, vault)
    add_whatsapp(api, desk, person, owner, connections)
    app.state.addresses = {(m, r.path) for r in api.routes for m in r.methods - {"HEAD"}}
    app.include_router(api)
    add_webhook(app, connections, workers, clock, vault)
    return app
