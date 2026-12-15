"""Tools for the SkillMe Week 2 triage agent."""
from datetime import date

# Fixed "today" so results are repeatable while you test.
TODAY = date(2026, 12, 13)
RETURN_WINDOW_DAYS = 30

# ---------- Fake order database ----------
ORDERS = {
    "A123": {"status": "Shipped", "eta": "2026-12-15", "item": "Wireless Mouse", "amount_inr": 799},
    "A124": {"status": "Processing", "eta": "2026-12-18", "item": "Mechanical Keyboard", "amount_inr": 3499},
    "A125": {"status": "Delivered", "delivered_on": "2026-12-08", "item": "USB-C Hub", "amount_inr": 1299},
    "A126": {"status": "Cancelled", "item": "Laptop Stand", "amount_inr": 999},
    "A127": {"status": "Out for delivery", "eta": "2026-12-12", "item": "Webcam", "amount_inr": 2499},
    "A128": {"status": "Delivered", "delivered_on": "2026-10-02", "item": "Monitor Light", "amount_inr": 1599},
    "A129": {"status": "Delivered", "delivered_on": "2026-12-01", "item": "Bluetooth Speaker", "amount_inr": 2999},
    "A130": {"status": "Shipped", "eta": "2026-12-17", "item": "Phone Case", "amount_inr": 399},
}


# ---------- Tool 1 (from Week 1) ----------
def lookup_order_status(order_id: str) -> dict:
    """Return the details of an order, or an error if it doesn't exist."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        return {"error": f"No order found with id '{order_id}'"}
    return {"order_id": order_id.strip().upper(), **order}


# ---------- Tool 2: simple keyword classifier ----------
CATEGORY_KEYWORDS = {
    "billing": ["charge", "double", "twice", "invoice", "payment", "refund",
                "money back", "billing", "price", "paid"],
    "shipping": ["shipping", "delivery", "delivered", "tracking", "where is my",
                 "delay", "package", "courier", "arrive", "status"],
    "bug": ["error", "crash", "bug", "log in", "login", "password",
            "not working", "freezes", "glitch", "website"],
}


def classify_ticket_category(text: str) -> dict:
    """Count keyword matches per category and return the best one."""
    text = text.lower()
    scores = {
        category: sum(1 for kw in keywords if kw in text)
        for category, keywords in CATEGORY_KEYWORDS.items()
    }
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return {"category": "other", "scores": scores}
    return {"category": best, "scores": scores}


# ---------- Tool 3: refund rules ----------
def check_refund_eligibility(order_id: str) -> dict:
    """Refund rule: only delivered orders, within 30 days of delivery."""
    order_id = order_id.strip().upper()
    order = ORDERS.get(order_id)
    if order is None:
        return {"error": f"No order found with id '{order_id}'"}

    status = order["status"]
    if status == "Delivered":
        delivered_on = date.fromisoformat(order["delivered_on"])
        days_since = (TODAY - delivered_on).days
        if days_since <= RETURN_WINDOW_DAYS:
            return {"order_id": order_id, "eligible": True,
                    "reason": f"Delivered {days_since} days ago, inside the {RETURN_WINDOW_DAYS}-day return window."}
        return {"order_id": order_id, "eligible": False,
                "reason": f"Delivered {days_since} days ago, outside the {RETURN_WINDOW_DAYS}-day return window."}
    if status == "Cancelled":
        return {"order_id": order_id, "eligible": False,
                "reason": "Order was cancelled. Any payment is refunded automatically in 5-7 days."}
    return {"order_id": order_id, "eligible": False,
            "reason": f"Order is '{status}', not delivered yet. A refund is only possible after delivery."}


# ---------- Tool schemas (the "menu" the model sees) ----------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order_status",
            "description": "Look up the status, item, amount and delivery dates of an order by its order id. Use this for any ticket that mentions an order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order id, e.g. 'A123'"}
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "classify_ticket_category",
            "description": "Classify a support ticket into billing, shipping, bug or other using simple keyword rules. This is only a SUGGESTION and can be wrong, so double-check it against what the customer actually wrote. Pass the ticket subject and body as text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The full ticket text (subject plus body)"}
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_refund_eligibility",
           "description": "Check whether a DELIVERED order is still inside the 30-day return window. Use it only when the customer wants to return an item or get a refund for it. It cannot detect duplicate charges and does not cover parcels lost in delivery.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "The order id, e.g. 'A125'"}
                },
                "required": ["order_id"],
            },
        },
    },
]

AVAILABLE_TOOLS = {
    "lookup_order_status": lookup_order_status,
    "classify_ticket_category": classify_ticket_category,
    "check_refund_eligibility": check_refund_eligibility,
}


def run_tool(name: str, arguments: dict) -> dict:
    """Run a tool by name; never crash if the model asks for something odd."""
    func = AVAILABLE_TOOLS.get(name)
    if func is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        return func(**arguments)
    except TypeError as e:
        return {"error": f"Bad arguments for {name}: {e}"}


if __name__ == "__main__":
    print(lookup_order_status("A123"))
    print(check_refund_eligibility("A125"))
    print(check_refund_eligibility("A128"))
    print(check_refund_eligibility("A124"))
    print(classify_ticket_category("My app crashes with an error"))
    print(classify_ticket_category("Do you sell gift cards?"))