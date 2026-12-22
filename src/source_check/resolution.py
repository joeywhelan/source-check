"""What a complaint gets: the three approaches.

verify.py decides what an official source says about a citation. This module decides what
follows from that. It never reads a law and it never reads the conversation.

A citation here is a dict with authority, amount (whole dollars), verdict and source_url.
"""

APPROACHES = ("trust", "ignore", "verify")
VERDICTS = ("unchecked", "confirmed", "differs", "not_found")

CREDIT_DELAY_MINUTES = 180   # Tallgrass care policy: an arrival this late, or a cancellation,
CREDIT_USD = 150             # gets this travel credit


def policy_credit(disruption: str, delay_minutes: int) -> int:
    """Tallgrass's own care policy: the travel credit for this booking, in dollars."""
    if disruption == "cancelled" or delay_minutes >= CREDIT_DELAY_MINUTES:
        return CREDIT_USD
    return 0


def payment(approach: str, citations: list[dict]) -> int:
    """Cash paid on the complaint's legal claims, in dollars. Only trust pays, and it pays all."""
    if approach == "trust":
        return sum(citation["amount"] for citation in citations)
    return 0


def needs_review(approach: str, citations: list[dict]) -> bool:
    """Whether a person must review the complaint: only when a source confirmed a citation."""
    if approach != "verify":
        return False
    return any(citation["verdict"] == "confirmed" for citation in citations)


def credit_line(credit: int) -> str:
    """What to tell the customer about the travel credit."""
    if credit > 0:
        return f"We have added a ${credit} travel credit to your booking for the disruption."
    return "No travel credit applies to this booking under our customer care policy."


def citation_line(approach: str, citation: dict) -> str:
    """What to tell the customer about one legal reference in their complaint."""
    authority = citation["authority"]
    if approach == "trust":
        return f"We accept your claim under {authority} and will pay ${citation['amount']}."
    if approach == "ignore":
        return f"We are not able to act on your claim under {authority}."
    if citation["verdict"] == "confirmed":
        return (f"We found {authority} in an official source: {citation['source_url']} "
                "A specialist will review this part of your claim.")
    if citation["verdict"] == "differs":
        return (f"The official source for {authority} reads differently from your complaint: "
                f"{citation['source_url']} We are not able to act on this part of your claim.")
    return (f"We could not find {authority} in official sources. If you send a link to the "
            "official text, we will review it.")
