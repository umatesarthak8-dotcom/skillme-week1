"""TicketPilot: a support-ticket triage agent with a multi-round tool-calling loop."""
import json
import logging
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq, RateLimitError

from tools import TOOLS, run_tool

load_dotenv()
client = Groq(api_key=os.environ["GROQ_API_KEY"])
MODEL = "openai/gpt-oss-20b"
MAX_ROUNDS = 5  # safety cap: max rounds of tool calls per ticket

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # hide noisy HTTP lines
log = logging.getLogger("triage")

# ---------- Step 3: the agent's job description ----------
SYSTEM_PROMPT =SYSTEM_PROMPT = """You are TicketPilot, a support ticket triage agent for an online electronics store.

Your job for every ticket:
1. Read the ticket carefully.
2. Gather the context you need with your tools BEFORE replying:
   - If the ticket mentions an order id, call lookup_order_status.
   - If the customer wants to return an item or get a refund for a delivered item, also call check_refund_eligibility.
   - Call classify_ticket_category to get a suggested category.
3. When you have what you need, stop calling tools and write your final answer in exactly this format:

CATEGORY: <billing, shipping, bug or other>
REPLY: <a short, polite reply of 2 to 4 sentences>

Rules:
- classify_ticket_category only counts keywords, so it can be wrong. Treat its result as a suggestion and choose the category that truly fits what the customer wrote. A crash, login problem or website error is a bug, even if the ticket also contains words like "twice" or "price".
- Base the reply only on facts returned by your tools. Do not invent dates, policies, fees, return labels or delivery steps.
- You cannot cancel orders, issue refunds, contact couriers or escalate to other teams yourself. Never say you have done these things. Say instead that a human support agent will follow up.
- Never promise a refund unless check_refund_eligibility says eligible is true.
- Duplicate charges, items marked delivered but never received, and questions about products or store policies that your tools cannot answer must be handed to a human support agent. Do not promise a refund for them and do not guess.
- If a tool returns an error, say so honestly instead of guessing.
"""


def format_ticket(ticket: dict) -> str:
    """Turn a ticket dictionary into the text the model reads."""
    return (
        f"Ticket {ticket['id']}\n"
        f"From: {ticket['customer_email']}\n"
        f"Order ID: {ticket['order_id'] or 'none given'}\n"
        f"Subject: {ticket['subject']}\n\n"
        f"{ticket['body']}"
    )


def call_model(messages: list):
    """Call the model. If Groq says 'too many requests', wait and try again."""
    for attempt in range(1, 4):
        try:
            return client.chat.completions.create(
                model=MODEL, messages=messages, tools=TOOLS, tool_choice="auto"
            )
        except RateLimitError:
            wait = 10 * attempt
            log.warning("Rate limited by Groq. Waiting %d seconds (attempt %d of 3)...", wait, attempt)
            time.sleep(wait)
    raise RuntimeError("Still rate limited after 3 attempts")


# ---------- Steps 4 and 5: the loop with a safety cap ----------
def run_agent(ticket: dict) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": format_ticket(ticket)},
    ]
    tools_called = []

    for round_number in range(1, MAX_ROUNDS + 1):
        response = call_model(messages)
        msg = response.choices[0].message

        # No tool calls means the model is done: this is the final answer.
        if not msg.tool_calls:
            return {"reply": msg.content or "", "tools_called": tools_called, "hit_cap": False}

        # Remember the model's request in the conversation.
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in msg.tool_calls
                ],
            }
        )

        # Run every tool the model asked for and send the results back.
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                args = {}
            result = run_tool(name, args)
            tools_called.append(name)
            log.info("round %d | %s(%s) -> %s", round_number, name, args, result)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": name,
                    "content": json.dumps(result),
                }
            )

    # We only get here if every round ended with more tool calls.
    log.warning("Ticket %s hit the cap of %d tool-call rounds without a final answer.",
                ticket["id"], MAX_ROUNDS)
    return {
        "reply": "AGENT STOPPED: hit the tool-call limit. Needs human review.",
        "tools_called": tools_called,
        "hit_cap": True,
    }


# ---------- Step 6: run tickets and show the results ----------
def parse_final_answer(reply: str):
    """Split the model's final answer into (category, reply text)."""
    category = "unknown"
    kept = []
    for line in reply.splitlines():
        if line.strip().upper().startswith("CATEGORY:"):
            category = line.split(":", 1)[1].strip().lower()
        else:
            kept.append(line)
    text = "\n".join(kept).strip()
    if text.upper().startswith("REPLY:"):
        text = text[len("REPLY:"):].strip()
    return category, text


def process_ticket(ticket: dict) -> dict:
    """Run the agent on one ticket, print the result, and return a record."""
    print("=" * 70)
    print(f"{ticket['id']} | {ticket['subject']}")
    try:
        result = run_agent(ticket)
    except Exception as e:  # one bad ticket should not stop the whole run
        log.error("Ticket %s failed: %s", ticket["id"], e)
        result = {"reply": f"ERROR: {e}", "tools_called": [], "hit_cap": False}

    category, text = parse_final_answer(result["reply"])
    print(f"Category : {category}")
    print(f"Tools    : {', '.join(result['tools_called']) or 'none'}")
    print(f"Reply    : {text}\n")
    return {
        "id": ticket["id"],
        "subject": ticket["subject"],
        "category": category,
        "tools_called": result["tools_called"],
        "hit_cap": result["hit_cap"],
        "reply": text,
    }


def load_tickets() -> list:
    path = Path(__file__).parent / "tickets.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    tickets = load_tickets()
    choice = sys.argv[1] if len(sys.argv) > 1 else "T-002"

    if choice.lower() == "all":
        records = []
        for t in tickets:
            records.append(process_ticket(t))
            time.sleep(1)  # be gentle with the free API limits
        out_path = Path(__file__).parent / "results.json"
        out_path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
        capped = sum(1 for r in records if r["hit_cap"])
        print("=" * 70)
        print(f"Done: {len(records)} tickets, {capped} hit the round cap. Saved to results.json")
    else:
        ticket = next((t for t in tickets if t["id"] == choice), None)
        if ticket is None:
            print(f"No ticket with id {choice}")
            sys.exit(1)
        process_ticket(ticket)