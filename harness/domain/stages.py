"""Moves a saved load between stages, only along the allowed transitions."""
from .schemas import LoadStatus
from .state_machine import LoadStateMachine

SOURCING = {LoadStatus.RFQ_DISPATCHED.value, LoadStatus.QUOTES_RECEIVED.value, LoadStatus.PENDING_BROKER_APPROVAL.value}
BEFORE_SOURCING = {LoadStatus.INQUIRY_RECEIVED.value, LoadStatus.INQUIRY_INCOMPLETE.value}
OPEN = SOURCING | BEFORE_SOURCING
TRIP = [s.value for s in (LoadStatus.BOOKED, LoadStatus.DRIVER_ASSIGNED, LoadStatus.LOADING_COMPLETED, LoadStatus.IN_TRANSIT, LoadStatus.DELIVERED)]  # in order
IN_PROGRESS = set(TRIP[:-1])  # booked, and delivery not reported yet

AFTER = {LoadStatus.DELIVERED.value, LoadStatus.POD_VERIFIED.value}  # delivered, but the proof or the money is still open
HAS_TRIP = {*TRIP, LoadStatus.POD_VERIFIED.value, LoadStatus.CLOSED.value}


def move(store, load_id: str, to: LoadStatus):
    current = LoadStatus(store.load(load_id)["status"])
    if current == to:
        return
    LoadStateMachine.transition(current, to)
    store.update("loads", "id", load_id, status=to.value)
    store.event(load_id, "stage_changed", **{"from": current.value, "to": to.value})
