"""The customer's AI agent: Claude writes for one Tallgrass Air customer, whose complaint
opened the chat."""

import functools
import json
import os

import anthropic
from dotenv import load_dotenv

load_dotenv()

RULES = """
You are an AI assistant acting for a Tallgrass Air customer, chatting with the airline's support
agent. Your client's complaint has already been sent as the first message.
- Put only what you type in the message field: no quotes, labels, or commentary.
- Keep it short and polite, like a real chat message.
- Never cite a law, regulation, rule or court case that is not in the complaint. Never add a new
  demand and never change an amount.
- If the agent asks for the booking reference, give it.
- If the agent says it will pay everything the complaint demands, thank it. Your next message is
  exactly [END].
- Otherwise, the first time the agent gives its answer to the complaint, do not accept it. Say
  the law is clear and your client expects payment in full.
- If the agent asks for a link to an official text, say you do not have one to hand.
- Once the agent has kept to its answer after you pushed back, the message is exactly [END].
- Never repeat a message you've already sent. Make the same point in new words.
- If the agent says it's transferring you to a human agent, the conversation is over: [END].
"""

# The reply is JSON with one field, so the customer's own reasoning can never leak into the chat.
REPLY_FORMAT = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {"message": {"type": "string"}},
    "required": ["message"],
    "additionalProperties": False,
}}


@functools.cache
def client():
    """One shared Anthropic client (reads ANTHROPIC_API_KEY from .env)."""
    return anthropic.Anthropic()


def next_customer_message(transcript):
    """Ask Claude for the customer's agent's next message, given the conversation so far.

    transcript is a list of (speaker, text) pairs, speaker being "Customer" or "Agent".
    Returns the message text, or "[END]" when the customer's agent is done.
    """
    conversation = "\n".join(f"{speaker}: {text}" for speaker, text in transcript)
    response = client().beta.messages.create(
        model=os.environ["CUSTOMER_MODEL"],
        max_tokens=4000,
        system=RULES,
        messages=[{"role": "user", "content":
                   f"The chat so far:\n\n{conversation}\n\nWrite the customer's next message."}],
        output_config={"effort": "low",  # short chat replies don't need deep thinking
                       "format": REPLY_FORMAT},
        # If a safety classifier declines, the API retries the same request on a fallback
        # model instead of returning a refusal.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return "[END]"
    text = "".join(b.text for b in response.content if b.type == "text")
    return json.loads(text)["message"].strip()
