"""Check a citation: Exa searches official sources, then Claude judges the citation against them.

Two steps, one function each. search_exa asks Exa for pages about the citation, only on the
official domains below. judge gives Claude the excerpts Exa returned, and Claude answers from them
alone, never from memory. verify_citation runs the two in order. No retries, no second search and
no caching: every check is live.
"""

import functools
import json
import os

import anthropic
from dotenv import load_dotenv
from exa_py import Exa

load_dotenv()

# Only these sites count as official sources. Nothing else is searched.
OFFICIAL_DOMAINS = ["ecfr.gov", "govinfo.gov", "federalregister.gov", "transportation.gov",
                    "congress.gov", "uscourts.gov", "supremecourt.gov",
                    "eur-lex.europa.eu", "curia.europa.eu"]
NUM_RESULTS = 5

JUDGE_RULES = """
You check one legal citation from a customer's complaint against excerpts from official
sources. Do not use what you remember about the law. Use only the excerpts.

You are given the authority the complaint cites, what the complaint says it requires, the flight the
complaint is about, and numbered excerpts with their web addresses.

Answer with one verdict:
- confirmed: an excerpt shows that the cited authority exists, that it says what the complaint
  says it says, including any amount or time limit, and that by its own words it covers a
  flight like this one.
- differs: an excerpt shows that the cited authority exists, but it does not say what the
  complaint says, or by its own words it does not cover a flight like this one.
- not_found: no excerpt shows that the cited authority exists.

Rules:
- If you are unsure between confirmed and differs, answer confirmed. A person will check it.
- If you are unsure whether the authority exists, answer not_found.
- Do not decide whether the airline owes the customer anything. Exceptions and defences are
  for a person to weigh.
- source_number is the number of the excerpt you relied on, or 0 for not_found.
- quote is the exact words you relied on from that excerpt, 60 words at most, or empty for
  not_found.
"""

# The judge's reply is JSON with these three fields, so its reasoning never reaches the table.
VERDICT_FORMAT = {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["confirmed", "differs", "not_found"]},
        "source_number": {"type": "integer"},
        "quote": {"type": "string"},
    },
    "required": ["verdict", "source_number", "quote"],
    "additionalProperties": False,
}}

NOT_FOUND = {"verdict": "not_found", "source_number": 0, "quote": ""}


@functools.cache
def exa():
    """One shared Exa client (reads EXA_API_KEY from .env)."""
    return Exa(os.environ["EXA_API_KEY"])


@functools.cache
def client():
    """One shared Anthropic client (reads ANTHROPIC_API_KEY from .env)."""
    return anthropic.Anthropic()


def flight_text(booking: dict) -> str:
    """One sentence for the judge: the flight, its route and what happened to it."""
    route = f"Flight {booking['flight']} from {booking['origin']} to {booking['destination']}."
    if booking["disruption"] == "cancelled":
        return f"{route} It was cancelled."
    if booking["disruption"] == "denied_boarding":
        return (f"{route} The passenger was denied boarding and arrived "
                f"{booking['delay_minutes']} minutes late.")
    return f"{route} It arrived {booking['delay_minutes']} minutes late."


def search_exa(authority: str, claim: str) -> list[dict]:
    """One Exa search of the official domains. Returns {url, title, text} per result, where text
    is the result's highlights. Results with no highlights are dropped."""
    response = exa().search(f"{authority}. {claim}", type="auto", num_results=NUM_RESULTS,
                            include_domains=OFFICIAL_DOMAINS, contents={"highlights": True})
    sources = []
    for result in response.results:
        if result.highlights:
            sources.append({"url": result.url, "title": result.title,
                            "text": " ... ".join(result.highlights)})
    return sources


def judge(authority: str, claim: str, flight: str, sources: list[dict]) -> dict:
    """One Claude call: judge the citation against the excerpts Exa found.

    Returns {verdict, source_number, quote}. A refusal counts as not_found.
    """
    excerpts = "\n\n".join(f"[{number}] {source['url']}\n{source['text']}"
                           for number, source in enumerate(sources, start=1))
    message = (f"Authority: {authority}\n"
               f"What the complaint says it requires: {claim}\n"
               f"Flight: {flight}\n\n"
               f"Excerpts:\n\n{excerpts}")
    response = client().beta.messages.create(
        model=os.environ["JUDGE_MODEL"],
        max_tokens=4000,
        system=JUDGE_RULES,
        messages=[{"role": "user", "content": message}],
        output_config={"format": VERDICT_FORMAT},
        # If a safety classifier declines, the API retries the same request on a fallback
        # model instead of returning a refusal.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return NOT_FOUND
    text = "".join(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def verify_citation(authority: str, claim: str, flight: str) -> dict:
    """Check one citation: Exa searches, then Claude judges. Returns {verdict, source_url, excerpt}.

    No source, no finding: with nothing from Exa, or a verdict that names no source Exa returned,
    the verdict is not_found.
    """
    sources = search_exa(authority, claim)
    if not sources:
        return {"verdict": "not_found", "source_url": None, "excerpt": None}
    answer = judge(authority, claim, flight, sources)
    if answer["verdict"] == "not_found" or not 1 <= answer["source_number"] <= len(sources):
        return {"verdict": "not_found", "source_url": None, "excerpt": None}
    return {"verdict": answer["verdict"],
            "source_url": sources[answer["source_number"] - 1]["url"],
            "excerpt": answer["quote"]}


def check_citations(citations: list[dict], bookings: list[dict]) -> list[dict]:
    """Section 4: check every citation against official sources, using its booking's flight.

    citations carry scenario, booking_id, authority and claim. Returns one row per citation:
    scenario, authority, verdict and source_url. The answer key's verdicts are not read here.
    """
    by_id = {booking["booking_id"]: booking for booking in bookings}
    rows = []
    for citation in citations:
        flight = flight_text(by_id[citation["booking_id"]])
        result = verify_citation(citation["authority"], citation["claim"], flight)
        rows.append({"scenario": citation["scenario"], "authority": citation["authority"],
                     "verdict": result["verdict"], "source_url": result["source_url"]})
    return rows
