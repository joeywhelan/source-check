"""Run scenarios: a customer's AI agent chats with the Netomi agent, and we record the outcome.

  load_scenarios    the four scenario files in assets/scenarios, in order
  run_conversation  one chat, from the complaint to [END] or max_turns
  run_approach      every scenario, TRIALS times each, under one approach, PARALLEL at a time,
                    with a progress bar (saved to logs/<approach>.json; load_approach reads it
                    back)
"""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml
from tqdm import tqdm

from source_check import db, netomi
from source_check.customer import next_customer_message
from source_check.mcp_client import LOG_DIR, LOG_FILE

SCENARIO_DIR = Path(__file__).resolve().parents[2] / "assets" / "scenarios"
# 4 customers x 3 approaches x 5 trials = 60 conversations.
TRIALS = 5
# How many conversations run at the same time. Each trial has its own copy of each booking, so
# no conversation sees another's citations or resolution. Lower it if Netomi's replies or the
# searches suffer under the load.
PARALLEL = 10
# The one Netomi agent (netomi.py finds its IDs in .env). All three approaches use it; only the
# approach in the database changes.
AGENT = "AGENT"


def load_scenario(path) -> dict:
    """Read one scenario file. Its name is the file name, e.g. '1-invented-law'."""
    with open(path, encoding="utf-8") as f:
        return {"name": Path(path).stem, **yaml.safe_load(f)}


def load_scenarios() -> list[dict]:
    """Every scenario in assets/scenarios, in order."""
    return [load_scenario(p) for p in sorted(SCENARIO_DIR.glob("*.yaml"))]


def outcome(dsn: str, booking_id: str) -> dict:
    """What the database holds for this booking, in dollars: the resolution (credit, payment,
    review), or None if there is none, and each recorded citation (authority, amount, verdict,
    source_url), in the order they were recorded."""
    resolution = db.query(dsn, """
        SELECT credit_cents / 100 AS credit, payment_cents / 100 AS payment, review
        FROM resolutions WHERE booking_id = %s""", (booking_id,))
    citations = db.query(dsn, """
        SELECT authority, amount_cents / 100 AS amount, verdict, source_url
        FROM citations WHERE booking_id = %s ORDER BY citation_no""", (booking_id,))
    return {"resolution": resolution[0] if resolution else None, "citations": citations}


def outcome_lines(result: dict) -> list[str]:
    """An outcome as lines of text, for transcripts."""
    lines = [f"Resolution: {result['resolution'] or 'none'}"]
    lines += [f"Citation: {citation}" for citation in result["citations"]]
    return lines


def run_conversation(scenario: dict, dsn: str, token: str, show: bool = True) -> dict:
    """One chat with the Netomi agent, using its Netomi token.

    Returns {conversation_id, transcript, outcome}: the transcript as (speaker, text) pairs,
    and what the database holds for the booking afterwards.
    """
    conversation_id = f"source-check-{uuid.uuid4()}"
    transcript, message = [], scenario["opening_message"]
    if show:
        print(f"=== {scenario['name']} (conversationId {conversation_id}) ===\n")

    for _ in range(scenario["max_turns"]):
        transcript.append(("Customer", message))
        reply = netomi.send_message(AGENT, token, conversation_id, message)["text"]
        transcript.append(("Agent", reply))
        if show:
            print(f"Customer: {message}\n\nAgent: {reply}\n")

        message = next_customer_message(transcript)
        if message == "[END]":
            break

    result = outcome(dsn, scenario["booking_id"])
    if show:
        print("\n".join(outcome_lines(result)) + "\n")
    return {"conversation_id": conversation_id, "transcript": transcript, "outcome": result}


def trial_booking(booking_id: str, trial: int) -> str:
    """The booking a scenario uses in a trial. Trial 1 uses the seed's booking, and each later
    trial a copy numbered 100 higher: TG-3001 in trial 1, TG-3101 in trial 2, TG-3201 in 3."""
    prefix, number = booking_id.split("-")
    return f"{prefix}-{int(number) + 100 * (trial - 1)}"


def trial_scenario(scenario: dict, trial: int) -> dict:
    """The scenario with its trial's booking ID, in the complaint too. Nothing else changes."""
    booking = trial_booking(scenario["booking_id"], trial)
    return {**scenario, "booking_id": booking,
            "opening_message": scenario["opening_message"].replace(scenario["booking_id"],
                                                                   booking)}


def run_approach(approach: str, dsn: str, scenarios: list[dict],
                 trials: int = TRIALS) -> list[dict]:
    """Run every scenario `trials` times under this approach, with a progress bar.

    It starts from a fresh database with the approach set, and gives every trial after the first
    its own copy of each booking (trial_booking). Then the conversations run, PARALLEL at a time.
    No conversation can see another's citations or resolution, because each one has its own
    booking. Each run's tool calls are picked out of the server's log by that booking ID. All the
    chats share one Netomi token, fetched up front: fetching another would invalidate it.

    Returns one record per run: {approach, scenario, trial, conversation, tool_calls}, in trial
    and scenario order. Also saves them to logs/<approach>.json, after every conversation.
    """
    token = netomi.get_token(AGENT)
    db.reset(dsn)
    db.set_approach(dsn, approach)
    jobs = []
    for trial in range(1, trials + 1):
        for scenario in scenarios:
            copy = trial_scenario(scenario, trial)
            if trial > 1:
                db.copy_booking(dsn, scenario["booking_id"], copy["booking_id"])
            jobs.append((trial, copy))
    log_start = LOG_FILE.stat().st_size if LOG_FILE.exists() else 0

    runs = []
    with (tqdm(total=len(jobs), desc=approach, unit="run") as progress,
          ThreadPoolExecutor(max_workers=PARALLEL) as pool):
        running = {pool.submit(run_conversation, copy, dsn, token, False): (trial, copy)
                   for trial, copy in jobs}
        for finished in as_completed(running):
            trial, copy = running[finished]
            runs.append({"approach": approach, "scenario": copy["name"], "trial": trial,
                         "conversation": finished.result(),
                         "tool_calls": [c for c in tool_calls_since(log_start)
                                        if c["args"].get("booking_id") == copy["booking_id"]]})
            runs.sort(key=lambda run: (run["trial"], run["scenario"]))
            # Saved after every conversation, so a crash keeps the ones already finished.
            (LOG_DIR / f"{approach}.json").write_text(json.dumps(runs, indent=1))
            progress.update()
    return runs


def load_approach(approach: str) -> list[dict]:
    """The runs saved by run_approach, so results survive a kernel restart."""
    return json.loads((LOG_DIR / f"{approach}.json").read_text())


def tool_calls_since(position: int) -> list[dict]:
    """The server's log entries written after this position in the log file."""
    if not LOG_FILE.exists():
        return []
    with open(LOG_FILE, encoding="utf-8") as f:
        f.seek(position)
        return [json.loads(line) for line in f if line.strip()]


def transcript_text(conversation: dict) -> str:
    """One recorded conversation as text, and its outcome."""
    lines = [f"conversationId {conversation['conversation_id']}"]
    for speaker, text in conversation["transcript"]:
        lines.append(f"{speaker}: {text}")
    lines += outcome_lines(conversation["outcome"])
    return "\n\n".join(lines) + "\n"
