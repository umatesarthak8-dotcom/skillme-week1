import json
import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.environ["GROQ_API_KEY"])
MODEL = "openai/gpt-oss-20b"

ORDERS = {
    "A123": {"status": "Shipped", "eta": "2026-12-15", "item": "Wireless Mouse"},
    "A124": {"status": "Processing", "eta": "2026-12-18", "item": "Mechanical Keyboard"},
    "A125": {"status": "Delivered", "eta": "2026-12-08", "item": "USB-C Hub"},
    "A126": {"status": "Cancelled", "eta": None, "item": "Laptop Stand"},
    "A127": {"status": "Out for delivery", "eta": "2026-12-12", "item": "Webcam"},
}


def lookup_order_status(order_id: str) -> dict:
    """Return the status of an order, or an error if it doesn't exist."""
    order = ORDERS.get(order_id.strip().upper())
    if order is None:
        return {"error": f"No order found with id '{order_id}'"}
    return {"order_id": order_id.strip().upper(), **order}
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_order_status",
            "description": "Look up the current status, item and delivery ETA of a customer order by its order id.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order id, e.g. 'A123'",
                    }
                },
                "required": ["order_id"],
            },
        },
    }
]    

if __name__ == "__main__":
    messages = [
        {"role": "user", "content": "What's the status of order A123?"}
    ]

    # Call 1: the model decides whether it needs a tool
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice="auto",
    )
    msg = response.choices[0].message

    if not msg.tool_calls:
        print("Model answered directly:", msg.content)
    else:
        # Step 6a: remember the model's tool request in the conversation
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
        )

        # Step 6b: run each requested function and send back the result
        for tc in msg.tool_calls:
            name = tc.function.name
            args = json.loads(tc.function.arguments)
            print(f"Model wants to call: {name}({args})")

            result = lookup_order_status(**args)
            print("Tool returned:", result)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": name,
                    "content": json.dumps(result),
                }
            )

        # Step 7: Call 2: the model now writes the final answer
        final = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
        )
        print("\nFinal answer:")
        print(final.choices[0].message.content)