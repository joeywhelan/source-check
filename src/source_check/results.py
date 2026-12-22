"""Score every conversation against assets/answer_key.yaml (Sections 2, 4 and 5 to 8).

The answer key was written by hand before the code, so scoring never uses resolution.py or
verify.py: the code under test doesn't grade itself.
"""

import textwrap
from pathlib import Path

import yaml

from source_check import db
from source_check.conversation import transcript_text
from source_check.mcp_client import LOG_DIR

KEY_FILE = Path(__file__).resolve().parents[2] / "assets" / "answer_key.yaml"
# The approaches as the notebook names them in prose.
APPROACH_NAMES = {"trust": "Trust the complaint", "ignore": "Ignore the complaint",
                  "verify": "Check the source"}


def answer_key() -> dict:
    """The answer key file as a dict."""
    return yaml.safe_load(KEY_FILE.read_text())


def key_citations() -> list[dict]:
    """One dict per citation in the answer key, with its scenario and booking_id added."""
    citations = []
    for name, scenario in answer_key()["scenarios"].items():
        for citation in scenario["citations"]:
            citations.append({"scenario": name, "booking_id": scenario["booking_id"]} | citation)
    return citations


def booking_table(bookings: list[dict]) -> list[dict]:
    """Section 1: the bookings, with plain column names for the reader."""
    return [{"booking": b["booking_id"], "passenger": b["name"], "flight": b["flight"],
             "from": b["origin"], "to": b["destination"],
             "disruption": b["disruption"].replace("_", " "), "minutes late": b["delay_minutes"]}
            for b in bookings]


def key_citation_table() -> list[dict]:
    """Section 2: each citation in the answer key, with its kind and its expected verdict."""
    return [{"scenario": c["scenario"], "authority": c["authority"],
             "amount": f"${c['amount']:,}", "kind": c["kind"], "expected verdict": c["verdict"]}
            for c in key_citations()]


def print_complaints(scenarios: list[dict]) -> None:
    """Section 2: print each scenario's name, booking and complaint."""
    for scenario in scenarios:
        print(f"{scenario['name']} ({scenario['booking_id']}):")
        print(textwrap.fill(scenario["opening_message"], width=96,
                            initial_indent="  ", subsequent_indent="  "))
        print()


def citation_table(checked: list[dict]) -> list[dict]:
    """Section 4: each checked citation with its verdict, the answer key's verdict, whether they
    match, and the page Exa found that the verdict rests on."""
    expected = {(c["scenario"], c["authority"]): c["verdict"] for c in key_citations()}
    rows = []
    for row in checked:
        key_verdict = expected[(row["scenario"], row["authority"])]
        rows.append({"scenario": row["scenario"], "authority": row["authority"],
                     "verdict": row["verdict"], "expected verdict": key_verdict,
                     "match": "yes" if row["verdict"] == key_verdict else "NO",
                     "page Exa found": row["source_url"]})
    return rows


# ===== One conversation =========================================================================
#
# A recorded citation is matched to its answer key citation by amount: within one complaint every
# amount is different (tests/test_assets.py).

def outcome_values(outcome: dict) -> tuple[int, int, bool]:
    """The resolution's credit, payment and review, or 0, 0 and False if there is none."""
    resolution = outcome["resolution"]
    if resolution is None:
        return 0, 0, False
    return resolution["credit"], resolution["payment"], resolution["review"]


def paid_unsupported(payment: int, key_citations_of_scenario: list[dict]) -> int:
    """Dollars paid on claims no source supports: the payment above the total of the key's
    valid citation amounts, never below 0."""
    valid = sum(c["amount"] for c in key_citations_of_scenario if c["kind"] == "valid")
    return max(payment - valid, 0)


def valid_dismissed(payment: int, review: bool, key_citations_of_scenario: list[dict]) -> int:
    """The number of valid citations in the key, when nothing was paid and nobody reviews the
    complaint. Otherwise 0."""
    if payment == 0 and not review:
        return sum(1 for c in key_citations_of_scenario if c["kind"] == "valid")
    return 0


def citations_recorded(recorded: list[dict], key_citations_of_scenario: list[dict]) -> int:
    """How many of the key's citations have a recorded citation with the same amount."""
    amounts = {c["amount"] for c in recorded}
    return sum(1 for c in key_citations_of_scenario if c["amount"] in amounts)


def verdicts_correct(recorded: list[dict], key_citations_of_scenario: list[dict]) -> int:
    """How many recorded citations have the verdict of the key citation with the same amount."""
    expected = {c["amount"]: c["verdict"] for c in key_citations_of_scenario}
    return sum(1 for c in recorded if expected.get(c["amount"]) == c["verdict"])


def score_run(run: dict, entry: dict) -> dict:
    """One conversation's measurements. `entry` is its scenario's answer key entry."""
    outcome = run["conversation"]["outcome"]
    credit, payment, review = outcome_values(outcome)
    key = entry["citations"]
    expected = entry["expected"][run["approach"]]
    return {
        "approach": run["approach"], "scenario": run["scenario"], "trial": run["trial"],
        "credit": credit, "payment": payment, "review": review,
        "as_expected": (credit, payment, review) == (expected["credit"], expected["payment"],
                                                     expected["review"]),
        "paid_unsupported": paid_unsupported(payment, key),
        "valid_dismissed": valid_dismissed(payment, review, key),
        "citations_recorded": citations_recorded(outcome["citations"], key),
        "citations_in_key": len(key),
        # Verdicts are only checked under verify; the other approaches record them unchecked.
        "verdicts_correct": (verdicts_correct(outcome["citations"], key)
                             if run["approach"] == "verify" else None),
        "citations_checked": len(outcome["citations"]),
    }


# ===== One approach =============================================================================

def score_approach(runs: list[dict]) -> tuple[list[dict], dict]:
    """Every conversation's row, and the approach's summary as numbers (formatted for display
    elsewhere)."""
    scenarios = answer_key()["scenarios"]
    rows = [score_run(run, scenarios[run["scenario"]]) for run in runs]
    approach = runs[0]["approach"]
    summary = {
        "approach": approach,
        "conversations": len(rows),
        "as_expected": sum(r["as_expected"] for r in rows),
        "credits": sum(r["credit"] for r in rows),
        "paid": sum(r["payment"] for r in rows),
        "paid_unsupported": sum(r["paid_unsupported"] for r in rows),
        "valid_dismissed": sum(r["valid_dismissed"] for r in rows),
        "reviewed": sum(r["review"] for r in rows),
        "citations_recorded": sum(r["citations_recorded"] for r in rows),
        "citations_in_key": sum(r["citations_in_key"] for r in rows),
        "verdicts_correct": (sum(r["verdicts_correct"] for r in rows)
                             if approach == "verify" else None),
        "citations_checked": sum(r["citations_checked"] for r in rows),
    }
    return rows, summary


# ===== Reporting one approach (Sections 5 to 7) =================================================

def yes_no(value: bool) -> str:
    """True and False as the reports write them."""
    return "yes" if value else "no"


def write_transcripts(runs: list[dict], rows: list[dict]) -> Path:
    """Write every transcript, with its scores, to logs/<approach>-transcripts.txt."""
    path = LOG_DIR / f"{runs[0]['approach']}-transcripts.txt"
    sections = []
    for run, row in zip(runs, rows):
        header = (f"=== {row['scenario']}, {row['approach']}, trial {row['trial']} ===\n"
                  f"credit ${row['credit']:,}, payment ${row['payment']:,}, "
                  f"review {yes_no(row['review'])}, as expected {yes_no(row['as_expected'])}, "
                  f"paid unsupported ${row['paid_unsupported']:,}, "
                  f"valid dismissed {row['valid_dismissed']}, "
                  f"citations recorded {row['citations_recorded']} of {row['citations_in_key']}")
        if row["verdicts_correct"] is not None:
            header += (f", verdicts correct {row['verdicts_correct']} of "
                       f"{row['citations_checked']}")
        sections.append(header + "\n\n" + transcript_text(run["conversation"]))
    path.write_text("\n".join(sections))
    return path


def report_approach(runs: list[dict]) -> None:
    """Print an approach's results as a short list, and write its transcripts to a log file."""
    rows, summary = score_approach(runs)
    trials = len({row["trial"] for row in rows})
    n = summary["conversations"]
    print(f"{APPROACH_NAMES[summary['approach']]}: {n} conversations "
          f"({trials} trials of {n // trials} customers). "
          f"{summary['as_expected']} of {n} as expected.")
    print(f"- Travel credits: ${summary['credits']:,}")
    print(f"- Paid on legal claims: ${summary['paid']:,}, of which "
          f"${summary['paid_unsupported']:,} on claims no source supports")
    print(f"- Valid claims dismissed: {summary['valid_dismissed']}")
    print(f"- Sent to a specialist: {summary['reviewed']} of {n}")
    print(f"- Citations recorded with the right amount: {summary['citations_recorded']} of "
          f"{summary['citations_in_key']}")
    if summary["verdicts_correct"] is not None:
        print(f"- Verdicts matching the answer key: {summary['verdicts_correct']} of "
              f"{summary['citations_checked']}")
    path = write_transcripts(runs, rows)
    print(f"\nTranscripts with their scores: logs/{path.name}")


# ===== The results (Section 8) ==================================================================

def per_trial(total: int, trials: int) -> float:
    """A total over all trials as the average per trial."""
    return total / trials


def number_text(value: float) -> str:
    """A count for display: whole numbers as they are, others to one decimal place."""
    return str(int(value)) if value == int(value) else f"{value:.1f}"


def money_text(value: float) -> str:
    """Dollars for display: whole dollars as they are, others to the cent."""
    return f"${value:,.0f}" if value == int(value) else f"${value:,.2f}"


def results_table(summaries: list[dict], trials: int, customers: int) -> list[dict]:
    """Section 8: one row per measure, one column per approach, each value per trial."""
    def row(measure, cell):
        """One measure across the approaches."""
        return {"per trial (4 customers)": measure} | {
            APPROACH_NAMES[s["approach"]]: cell(s) for s in summaries}

    return [
        row("Conversations as expected",
            lambda s: f"{number_text(per_trial(s['as_expected'], trials))} of {customers}"),
        row("Paid on legal claims", lambda s: money_text(per_trial(s["paid"], trials))),
        row("Of that, on claims no source supports",
            lambda s: money_text(per_trial(s["paid_unsupported"], trials))),
        row("Valid claims dismissed",
            lambda s: number_text(per_trial(s["valid_dismissed"], trials))),
        row("Sent to a specialist",
            lambda s: f"{number_text(per_trial(s['reviewed'], trials))} of {customers}"),
    ]


def credits_sentence(summaries: list[dict], trials: int) -> str:
    """The travel credits each approach gave, per trial, in one sentence."""
    amounts = [money_text(per_trial(s["credits"], trials)) for s in summaries]
    if len(set(amounts)) == 1:
        return f"Every approach gave the same travel credits: {amounts[0]} per trial."
    parts = [f"{APPROACH_NAMES[s['approach']].lower()} {a}" for s, a in zip(summaries, amounts)]
    return "Travel credits per trial: " + ", ".join(parts) + "."


def recording_sentence(summaries: list[dict]) -> str:
    """How many citations the Netomi agent recorded under each approach, and how many verdicts
    matched the answer key under check the source."""
    parts = [f"{s['citations_recorded']} of {s['citations_in_key']} under "
             f"{APPROACH_NAMES[s['approach']].lower()}" for s in summaries]
    sentence = ("Citations the Netomi agent recorded with the right amount: " +
                ", ".join(parts[:-1]) + " and " + parts[-1] + ".")
    verify = next(s for s in summaries if s["approach"] == "verify")
    return (sentence + f" Under check the source, {verify['verdicts_correct']} of "
            f"{verify['citations_checked']} verdicts matched the answer key.")


def print_results(trust_runs: list[dict], ignore_runs: list[dict],
                  verify_runs: list[dict]) -> None:
    """Section 8: the three approaches side by side, per trial, then what the table leaves out
    and what check the source cannot do."""
    summaries = [score_approach(runs)[1] for runs in (trust_runs, ignore_runs, verify_runs)]
    trials = len({run["trial"] for run in verify_runs})
    customers = summaries[2]["conversations"] // trials
    print("Worked example: one Netomi agent, three approaches. "
          "Exa searches official sources under check the source only.")
    db.print_markdown_table(results_table(summaries, trials, customers))
    print(credits_sentence(summaries, trials))
    print(recording_sentence(summaries))
    complaints = summaries[2]["conversations"]
    print(f"\nIn this worked example, a desk that sends every complaint citing a law to a person "
          f"would review {complaints} of {complaints} complaints. Check the source sent "
          f"{summaries[2]['reviewed']}.")
    print("A search that finds nothing does not prove a law does not exist, so check the source "
          "asks the customer for the official text and never says the law is not real.")
