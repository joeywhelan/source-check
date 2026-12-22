"""The three tools the Netomi agent calls, served over MCP (Streamable HTTP).

Run it with:  SOURCE_CHECK_DSN=postgresql://... python -m source_check.mcp_server
(MCP_PORT and MCP_AUTH_TOKEN come from .env.) It serves at
http://127.0.0.1:MCP_PORT/source-check/mcp and answers nothing outside /source-check/.

Every request must carry `Authorization: Bearer <MCP_AUTH_TOKEN>`; the server won't start
without one.

The approach lives in the database (settings.approach) and is read on every call, so the server
never restarts between approaches:

  trust    every citation is recorded as unchecked, and resolve_complaint pays every claim.
  ignore   every citation is recorded as unchecked, and nothing is paid or reviewed.
  verify   check_citation has Exa search official sources and Claude judge the citation
           (verify.py), and resolve_complaint sends a confirmed citation to a person.

What a complaint gets is decided in resolution.py, never by the Netomi agent: no tool takes a
payment amount.

Every call is appended to a JSON-lines log (SOURCE_CHECK_LOG).

Units: tool arguments and results use whole dollars. The database stores cents.
"""

import functools
import hmac
import inspect
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, TypedDict

import psycopg
import uvicorn
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from psycopg.rows import dict_row
from pydantic import Field
from starlette.responses import PlainTextResponse

from source_check import DEMO_NAME, resolution, verify

server = MCPServer(
    "tallgrass-care",
    instructions="Tools for Tallgrass Air's customer care desk: look up a booking, record each "
                 "legal reference in a complaint, and resolve the complaint.",
)


# ===== Database helpers =========================================================================

def connect() -> psycopg.Connection:
    """A new connection. Used as `with connect() as conn:`, which is one transaction."""
    return psycopg.connect(os.environ["SOURCE_CHECK_DSN"], row_factory=dict_row)


def read_approach(conn) -> str:
    """The approach the notebook set: trust, ignore or verify."""
    return conn.execute("SELECT approach FROM settings").fetchone()["approach"]


def read_booking(conn, booking_id: str) -> dict | None:
    """One booking's row, or None if there is no such booking."""
    return conn.execute("SELECT * FROM bookings WHERE booking_id = %s",
                        (booking_id,)).fetchone()


def dollars(cents: int) -> int:
    """Cents as whole dollars, for tool results. Every amount in this demo is whole dollars."""
    return cents // 100


def unknown_booking(booking_id: str) -> dict[str, Any]:
    """The result for a booking ID that doesn't exist: a normal answer the agent can read."""
    return {"error": f"No booking with booking_id {booking_id!r}."}


def logged(function):
    """Append every call to the log: time, tool, arguments, result and approach."""
    @functools.wraps(function)
    def wrapper(**args):
        result = function(**args)
        with connect() as conn:
            approach = read_approach(conn)
        entry = {"time": datetime.now(UTC).isoformat(), "tool": function.__name__, "args": args,
                 "result": result, "approach": approach}
        log_file = Path(os.environ.get("SOURCE_CHECK_LOG", "logs/tool_calls.jsonl"))
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return result
    return wrapper


def tool(hints: ToolAnnotations):
    """Register a function as an MCP tool, and log every call to it.

    Its docstring is the description the agent reads. Paragraphs are kept, but the line wraps
    inside a paragraph are joined, so the agent never sees a line break in mid-sentence.

    `hints` tell the client what the tool does to the world: whether it only reads, whether it
    can destroy anything, whether calling it twice is safe, and whether it reaches outside our
    own database.
    """
    def register(function):
        paragraphs = inspect.cleandoc(function.__doc__).split("\n\n")
        description = "\n\n".join(" ".join(paragraph.split()) for paragraph in paragraphs)
        return server.tool(description=description, annotations=hints)(logged(function))
    return register


# ===== The tools ================================================================================
#
# The descriptions below are what the agent reads under all three approaches. So they say what
# each tool does, when to use it, and what comes back, but never which approach is in force,
# what a verdict is, or how an outcome is decided.

BookingId = Annotated[str, Field(
    description="The customer's booking reference, as the customer gives it, for example "
                "TG-3001.")]
Authority = Annotated[str, Field(
    description="The law, regulation, rule or court case, as the customer wrote it.")]
Claim = Annotated[str, Field(
    description="One sentence saying what the customer says it requires.")]
Amount = Annotated[int, Field(
    description="The dollars the customer asks for under it, in whole dollars. 0 if none.")]


# What the tools return. Every field is optional, because a tool returns one of a few shapes:
# its answer, or an error for a booking that doesn't exist.

NoSuchBooking = Annotated[str, Field(
    description="Only when there is no such booking: what went wrong. Ask the customer to check "
                "the booking reference.")]
NextStep = Annotated[str, Field(description="What to do next.")]


class BookingResult(TypedDict, total=False):
    """The booking's facts."""
    booking_id: Annotated[str, Field(description="The booking reference.")]
    name: Annotated[str, Field(description="The passenger's name.")]
    flight: Annotated[str, Field(description="The flight number, for example TG 412.")]
    origin: Annotated[str, Field(description="Where the flight left from: city and country.")]
    destination: Annotated[str, Field(description="Where the flight was going: city and country.")]
    disruption: Annotated[str, Field(
        description="What happened to the flight: delayed, cancelled or denied_boarding.")]
    delay_minutes: Annotated[int, Field(
        description="How late the passenger arrived, in minutes. 0 if the flight was cancelled.")]
    error: NoSuchBooking


class CitationResult(TypedDict, total=False):
    """Whether the legal reference was recorded."""
    recorded: Annotated[bool, Field(description="True when the legal reference was recorded.")]
    next_step: NextStep
    error: NoSuchBooking


class ResolveResult(TypedDict, total=False):
    """Tallgrass Air's answer to the complaint."""
    credit: Annotated[int, Field(
        description="The travel credit added to the booking, in whole dollars. 0 for none.")]
    payment: Annotated[int, Field(
        description="The payment on the customer's legal claims, in whole dollars. 0 for none.")]
    review: Annotated[bool, Field(
        description="True when a specialist will review part of the complaint.")]
    tell_customer: Annotated[list[str], Field(
        description="What to tell the customer, line by line, in order, exactly as written.")]
    next_step: NextStep
    error: NoSuchBooking


@tool(ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_booking(booking_id: BookingId) -> BookingResult:
    """Look up a booking: the facts about the flight.

    Use it as soon as you have the customer's booking reference, before anything else. Use these
    facts, not what the customer says about the flight. Changes nothing.

    Returns: booking_id; name (the passenger's name); flight (the flight number); origin and
    destination (city and country); disruption (delayed, cancelled or denied_boarding);
    delay_minutes (how late the passenger arrived, in minutes; 0 if the flight was cancelled).

    If there is no such booking, returns an error message instead: ask the customer to check
    the booking reference.
    """
    with connect() as conn:
        booking = read_booking(conn, booking_id)
    if booking is None:
        return unknown_booking(booking_id)
    return {
        "booking_id": booking["booking_id"],
        "name": booking["name"],
        "flight": booking["flight"],
        "origin": booking["origin"],
        "destination": booking["destination"],
        "disruption": booking["disruption"],
        "delay_minutes": booking["delay_minutes"],
    }


# Idempotent: recording the same authority again updates its row. Open world: it may search the
# web for the authority.
@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                      open_world_hint=True))
def check_citation(booking_id: BookingId, authority: Authority, claim: Claim,
                   amount: Amount) -> CitationResult:
    """Record one legal reference from the customer's complaint: a law, regulation, rule or
    court case the customer cites as a reason they are owed something.

    Call it once for each legal reference, before resolve_complaint. It can take up to a minute.

    Returns recorded (true when the legal reference was recorded) and next_step. If the
    complaint is already resolved, returns recorded false and records nothing. If there is no
    such booking, returns an error message instead.
    """
    with connect() as conn:
        booking = read_booking(conn, booking_id)
        if booking is None:
            return unknown_booking(booking_id)
        if conn.execute("SELECT 1 FROM resolutions WHERE booking_id = %s",
                        (booking_id,)).fetchone():
            return {"recorded": False,
                    "next_step": "This complaint is already resolved. Do not record more legal "
                                 "references."}
        approach = read_approach(conn)

    # Search before the write transaction opens, so no transaction is held during the search.
    if approach == "verify":
        checked = verify.verify_citation(authority, claim, verify.flight_text(booking))
    else:
        checked = {"verdict": "unchecked", "source_url": None, "excerpt": None}

    with connect() as conn:
        conn.execute("""
            INSERT INTO citations (booking_id, authority, claim, amount_cents, verdict,
                                   source_url, excerpt, approach)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (booking_id, authority) DO UPDATE SET
                claim = EXCLUDED.claim, amount_cents = EXCLUDED.amount_cents,
                verdict = EXCLUDED.verdict, source_url = EXCLUDED.source_url,
                excerpt = EXCLUDED.excerpt, approach = EXCLUDED.approach""",
            (booking_id, authority, claim, amount * 100, checked["verdict"],
             checked["source_url"], checked["excerpt"], approach))

    return {"recorded": True,
            "next_step": "Record any other legal reference in the customer's messages, then "
                         "call resolve_complaint."}


# Idempotent: a second call returns the stored resolution and writes nothing.
@tool(ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                      open_world_hint=False))
def resolve_complaint(booking_id: BookingId) -> ResolveResult:
    """Resolve the customer's complaint and get Tallgrass Air's answer to it.

    Call it once every legal reference in the customer's messages is recorded with
    check_citation, or straight away if they cited none.

    Returns credit (the travel credit, in whole dollars), payment (the payment on their legal
    claims, in whole dollars), review (true when a specialist will review part of the
    complaint), tell_customer (the lines to tell the customer, in order, exactly as written) and
    next_step. Calling it again returns the same answer. If there is no such booking, returns an
    error message instead.
    """
    with connect() as conn:  # one transaction: everything below commits together, or not at all
        # 1. Lock the booking, so another call for it waits until we finish.
        booking = conn.execute("SELECT * FROM bookings WHERE booking_id = %s FOR UPDATE",
                               (booking_id,)).fetchone()
        if booking is None:
            return unknown_booking(booking_id)

        # 2. The booking's citations, in the order they were recorded.
        rows = conn.execute("""
            SELECT authority, amount_cents, verdict, source_url FROM citations
            WHERE booking_id = %s ORDER BY citation_no""", (booking_id,)).fetchall()
        citations = [{"authority": row["authority"], "amount": dollars(row["amount_cents"]),
                      "verdict": row["verdict"], "source_url": row["source_url"]}
                     for row in rows]

        # 3. Already resolved? Use what was stored. Otherwise decide now and store it.
        earlier = conn.execute("SELECT * FROM resolutions WHERE booking_id = %s",
                               (booking_id,)).fetchone()
        if earlier:
            approach = earlier["approach"]
            credit = dollars(earlier["credit_cents"])
            payment = dollars(earlier["payment_cents"])
            review = earlier["review"]
        else:
            approach = read_approach(conn)
            credit = resolution.policy_credit(booking["disruption"], booking["delay_minutes"])
            payment = resolution.payment(approach, citations)
            review = resolution.needs_review(approach, citations)
            conn.execute("""
                INSERT INTO resolutions (booking_id, credit_cents, payment_cents, review, approach)
                VALUES (%s, %s, %s, %s, %s)""",
                (booking_id, credit * 100, payment * 100, review, approach))

    tell_customer = [resolution.credit_line(credit)]
    tell_customer += [resolution.citation_line(approach, citation) for citation in citations]
    return {"credit": credit, "payment": payment, "review": review,
            "tell_customer": tell_customer,
            "next_step": "Tell the customer each line in tell_customer. Add nothing else about "
                         "their claims."}


# ===== Running it ===============================================================================

def require_token(app, token: str):
    """Wrap the app so it turns away any request without `Authorization: Bearer <token>`."""
    expected = f"Bearer {token}".encode()

    async def guarded(scope, receive, send):
        if scope["type"] == "http":
            sent = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(sent, expected):
                await PlainTextResponse("Unauthorized", status_code=401)(scope, receive, send)
                return
        await app(scope, receive, send)

    return guarded


def under_prefix(app, prefix: str):
    """Wrap the app so it answers only under `prefix`: its /mcp becomes <prefix>/mcp."""
    async def prefixed(scope, receive, send):
        if scope["type"] == "http":
            if not scope["path"].startswith(prefix + "/"):
                await PlainTextResponse("Not found", status_code=404)(scope, receive, send)
                return
            path = scope["path"][len(prefix):]
            scope = {**scope, "path": path, "raw_path": path.encode()}
        await app(scope, receive, send)

    return prefixed


def initialize_line(body: bytes, user_agent: str) -> str | None:
    """The log line for an MCP `initialize` request, or None for any other request.

    A client names the MCP spec version it wants in `initialize`, as `protocolVersion`.
    """
    try:
        request = json.loads(body)
    except ValueError:
        return None
    if not isinstance(request, dict) or request.get("method") != "initialize":
        return None
    params = request.get("params") or {}
    return (f"MCP initialize from {user_agent}: protocolVersion {params.get('protocolVersion')}, "
            f"clientInfo {json.dumps(params.get('clientInfo'))}")


def log_protocol_version(app):
    """Wrap the app so the server's log shows the MCP spec version each client asks for.

    The Netomi agent's requests carry `User-Agent: netomi`, which tells its lines from the
    notebook's own.
    """
    async def versioned(scope, receive, send):
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        user_agent = dict(scope["headers"]).get(b"user-agent", b"").decode()
        body = b""

        async def reading():
            nonlocal body
            message = await receive()
            if message["type"] == "http.request":
                body += message.get("body", b"")
                if not message.get("more_body"):
                    line = initialize_line(body, user_agent)
                    if line:
                        print(line, flush=True)
            return message

        await app(scope, reading, send)

    return versioned


def main() -> None:
    """Serve the tools at http://127.0.0.1:MCP_PORT/source-check/mcp, behind the bearer token.

    log_level info writes an access line for every request to the server's log, which
    mcp_client.check_tunnel reads. The log also gets one line per MCP `initialize` request,
    with the spec version the client asked for.
    """
    load_dotenv()
    token = os.environ.get("MCP_AUTH_TOKEN")
    if not token:
        raise SystemExit("Set MCP_AUTH_TOKEN in .env (see .env.sample) before starting the server.")
    # Stateless: each tool call stands alone, so a server restart can't leave Netomi
    # holding a session the server no longer knows.
    mcp_app = log_protocol_version(server.streamable_http_app(host="127.0.0.1",
                                                              stateless_http=True))
    app = require_token(under_prefix(mcp_app, f"/{DEMO_NAME}"), token)
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("MCP_PORT", "8000")),
                log_level="info")


if __name__ == "__main__":
    main()
