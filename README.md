# Week 1: First Tool-Calling Request

A small script where an LLM (Groq, `openai/gpt-oss-20b`) decides to call a
Python function, `lookup_order_status`, instead of only replying with text.

## What is a tool call?

An LLM can't run code or read your database. With tool calling, you describe
your functions to the model (name, description, parameters). When a user message
needs one, the model doesn't answer in text. It returns a structured request
such as `lookup_order_status(order_id="A123")`. Your code runs the function,
sends the result back as a `tool` message, and the model then writes the final
answer.

Flow:
1. User message + tool schema are sent to the model
2. The model returns a `tool_calls` request (function name + JSON arguments)
3. Our code runs the matching Python function
4. The result is sent back as a `tool` message
5. The model replies in natural language

## How to run

1. Get a free API key at https://console.groq.com
2. Create and activate a virtual environment:
   python -m venv .venv
   .venv\Scripts\activate
3. Install dependencies:
   pip install -r requirements.txt
4. Create a `.env` file in this folder containing:
   GROQ_API_KEY=your_key_here
5. Run:
   python main.py

## Example output

Model wants to call: lookup_order_status({'order_id': 'A123'})
Tool returned: {'order_id': 'A123', 'status': 'Shipped', 'eta': '2026-12-15', 'item': 'Wireless Mouse'}
Final answer: Order A123 (Wireless Mouse) has shipped, ETA 2026-12-15.

Try order ids A123 to A127, or a fake one like Z999 to see the error case.