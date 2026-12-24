"""What is owed on a booked load, and when a delivery proof is good enough. Nothing here moves money."""
from .financial import FinancialGuardrail

STAMP_SHARE = 0.80  # of the independent readings must plainly see the receiver's stamp or signature: more than this
LINES = {"advance": "Advance to the transporter", "balance": "Balance to the transporter", "shipper": "Payment from the shipper"}


def proof_holds(seen: int, readings: int, open_damage: int) -> bool:
    """The rule for POD_VERIFIED. The share is counted, never a confidence claimed by a model: one reading proves nothing, and with two both must see it."""
    return readings >= 2 and seen / readings > STAMP_SHARE and not open_damage


def owed(amount: float, charges: float, customer_rate: float) -> dict:
    """The same split as on the booking card. Loading charges are paid with the balance. The 1% TDS is held back, so it is not owed to the transporter."""
    split = FinancialGuardrail.calculate_payment_split(amount)
    return {"advance": split["advance_payable"], "balance": round(split["balance_payable"] + charges, 2), "shipper": customer_rate, "tds": split["tds_deduction"]}
