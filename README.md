# TicketPilot: Support Ticket Triage Agent

A small AI agent (Groq, `openai/gpt-oss-20b`) that reads a customer support ticket,
decides which tools it needs, gathers context, and drafts a short reply with a
suggested category. Built for the SkillMe AI Engineer internship.

- **Week 1:** a single tool call (`main.py`): the model asks for a Python function and we run it.
- **Week 2:** a full triage agent (`agent.py`): a loop where the model can call several tools in a row before answering.

## Files

| File | Purpose |
|------|---------|
| `tools.py` | The tools, their JSON schemas, a fake order database and `run_tool()` |
| `agent.py` | System prompt, the multi-round tool-calling loop, and the ticket runner |
| `tickets.json` | 14 fake support tickets (subject, body, customer email, order id) |
| `results_before.json` / `results.json` | Agent output before and after the prompt fixes |
| `main.py` | Week 1: first single tool call |

## The toolset

| Tool | What it does |
|------|--------------|
| `lookup_order_status(order_id)` | Returns the order's status, item, amount and delivery dates, or an error if the order does not exist |
| `classify_ticket_category(text)` | Simple keyword matching that returns `billing`, `shipping`, `bug` or `other`. It is only a suggestion and can be wrong |
| `check_refund_eligibility(order_id)` | Refund rule: the order must be delivered and within 30 days of delivery |

Each tool has a JSON schema (name, description, parameters) that the model reads to decide
when to use it. `run_tool()` runs a tool by name and returns an error dict instead of
crashing if the model asks for an unknown tool or sends bad arguments.

## How the multi-round tool-calling loop works

In Week 1 the model made one tool call and then answered. Here the code keeps looping:

1. Send the conversation (system prompt + ticket + any tool results so far) to the model.
2. If the model replies **without** tool calls, that is the final answer, so stop.
3. If it asks for tools, run each one, log the call with its arguments and result,
   and add the results to the conversation as `tool` messages.
4. Go back to step 1, so the model can decide to call another tool using what it just learned.

**Safety cap:** the loop runs at most `MAX_ROUNDS = 5` times per ticket. If the model is
still asking for tools after round 5, the code logs a `WARNING` and returns
"AGENT STOPPED: needs human review" instead of looping forever.

**Other safeguards:** Groq rate-limit errors are retried after a short wait, and one failing
ticket does not stop the rest of the run.

## How to run

1. Get a free API key at https://console.groq.com
2. Create and activate a virtual environment:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
4. Create a `.env` file containing `GROQ_API_KEY=your_key_here`
5. Run:
   ```
   python agent.py T-002     # one ticket
   python agent.py all       # all 14 tickets, saves results.json
   ```

Each run prints every tool call (arguments and result) and then each ticket's category,
tools called and drafted reply.

## Reviewing the outputs: what I found and fixed

After the first full run I read all 14 results and found these problems:

- **Wrong category:** T-004 ("app crashes") was labelled `billing`. The keyword classifier
  tied between billing ("twice" in "reinstalled it twice") and bug ("crash"), picked billing,
  and the model simply copied it.
- **Invented facts:** e.g. a "shipped on" date the tools never returned, and a claim that
  the store sells gift cards.
- **Actions the agent cannot do:** replies promised to cancel an order, contact the courier
  and forward issues to engineering.
- **Wrong use of the refund tool:** for a parcel marked delivered but never received (T-012),
  the agent offered a refund just because the order was inside the return window.

**Fix:** I rewrote the system prompt and two tool descriptions so that the classifier is treated
as a suggestion, the agent may not invent facts or claim actions it cannot take, and duplicate
charges, lost parcels and questions about store policy are handed to a human agent.

**Result after the fix:** (update this line after re-running, for example whether T-004 is now `bug`)

## Limitations

- The order database and tickets are fake and hard-coded.
- The keyword classifier is deliberately simple.
- The agent can only read data. It cannot cancel orders or issue refunds.