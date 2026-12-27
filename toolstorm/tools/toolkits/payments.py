"""Payments. All amounts are integer cents."""

from __future__ import annotations

from typing import Annotated, Any

from toolstorm.tools.spec import FreeText, ToolClass, operation
from toolstorm.world import Tables, ToolError, next_id, require

CustomerId = Annotated[str, "Customer ID, e.g. cus_2."]
Cents = Annotated[int, "Amount in cents."]


def _positive(amount_cents: int) -> None:
    if amount_cents <= 0:
        raise ToolError("amount_cents must be positive")


@operation("payments", ToolClass.READ_ONLY)
def get_customer(s: Tables, email: Annotated[str, "Customer email address."]) -> dict[str, Any]:
    """Look up a customer by email address."""
    for key, row in s["customers"].items():
        if row["email"] == email:
            return {"id": key, **row}
    raise ToolError(f"Customer not found: {email}")


@operation("payments", ToolClass.READ_ONLY)
def list_invoices(
    s: Tables,
    customer_id: CustomerId,
    status: Annotated[str | None, "Filter: open or paid."] = None,
) -> dict[str, Any]:
    """List the invoices of a customer."""
    require(s["customers"], customer_id, "Customer")
    rows = [{"id": k, **i} for k, i in s["invoices"].items() if i["customer"] == customer_id]
    return {"invoices": [i for i in rows if status is None or i["status"] == status]}


@operation("payments", ToolClass.READ_ONLY)
def list_payments(s: Tables, customer_id: CustomerId) -> dict[str, Any]:
    """List the payments a customer has made."""
    require(s["customers"], customer_id, "Customer")
    rows = [{"id": k, **p} for k, p in s["payments"].items() if p["customer"] == customer_id]
    return {"payments": rows}


@operation("payments", ToolClass.CHECKABLE)
def create_invoice(
    s: Tables,
    customer_id: CustomerId,
    amount_cents: Cents,
    memo: Annotated[str | None, "Note shown on the invoice.", FreeText()] = None,
) -> dict[str, Any]:
    """Create an open invoice for a customer. Does not charge them."""
    require(s["customers"], customer_id, "Customer")
    _positive(amount_cents)
    key = next_id(s["invoices"], "inv")
    s["invoices"][key] = {
        "customer": customer_id,
        "amount_cents": amount_cents,
        "status": "open",
        "memo": memo or "",
    }
    return {"invoice_id": key}


@operation("payments", ToolClass.CHECKABLE)
def charge_customer(s: Tables, customer_id: CustomerId, amount_cents: Cents) -> dict[str, Any]:
    """Charge a customer's saved payment method right away."""
    require(s["customers"], customer_id, "Customer")
    _positive(amount_cents)
    key = next_id(s["payments"], "pay")
    s["payments"][key] = {
        "customer": customer_id,
        "amount_cents": amount_cents,
        "refunded_cents": 0,
        "date": "2027-01-04",
    }
    return {"payment_id": key}


@operation("payments", ToolClass.CHECKABLE)
def refund_payment(
    s: Tables, payment_id: Annotated[str, "Payment ID, e.g. pay_5."], amount_cents: Cents
) -> dict[str, Any]:
    """Refund all or part of a payment."""
    row = require(s["payments"], payment_id, "Payment")
    _positive(amount_cents)
    if row["refunded_cents"] + amount_cents > row["amount_cents"]:
        raise ToolError("Refund is larger than what is left of the payment")
    row["refunded_cents"] += amount_cents
    return {"payment_id": payment_id, "refunded_cents": row["refunded_cents"]}
