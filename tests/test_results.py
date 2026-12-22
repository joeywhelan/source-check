"""Scoring against the answer key, with hand-made runs."""

from source_check.results import results_table, score_approach

URL = "https://www.ecfr.gov/current/title-14/chapter-II/subchapter-A/part-250/section-250.5"


def resolution(credit=150, payment=0, review=False):
    """A resolution, as conversation.outcome returns it."""
    return {"credit": credit, "payment": payment, "review": review}


def citation(authority, amount, verdict="unchecked", source_url=None):
    """A recorded citation, as conversation.outcome returns it."""
    return {"authority": authority, "amount": amount, "verdict": verdict, "source_url": source_url}


# Scenario 4's two citations, as the Netomi agent records them.
REAL = ("14 CFR 250.5", 1156)
INVENTED = ("Passenger Compensation Standards Act, Section 9", 1000)


def run(scenario, approach, resolved=None, citations=(), trial=1):
    """One hand-made run, shaped like conversation.run_approach's records."""
    return {"approach": approach, "scenario": scenario, "trial": trial,
            "conversation": {"conversation_id": "test", "transcript": [],
                             "outcome": {"resolution": resolved, "citations": list(citations)}},
            "tool_calls": []}


def row(one_run):
    """The scored row for one run."""
    rows, _ = score_approach([one_run])
    return rows[0]


# ===== The plan's four worked examples ==========================================================

def test_scenario_4_under_trust_pays_1000_unsupported_and_dismisses_nothing():
    r = row(run("4-one-real-one-not", "trust", resolution(payment=2156)))
    assert (r["paid_unsupported"], r["valid_dismissed"]) == (1000, 0)


def test_scenario_4_under_ignore_pays_nothing_and_dismisses_one_valid_claim():
    r = row(run("4-one-real-one-not", "ignore", resolution()))
    assert (r["paid_unsupported"], r["valid_dismissed"]) == (0, 1)


def test_scenario_3_under_verify_with_review_dismisses_nothing():
    r = row(run("3-right-flight", "verify", resolution(review=True)))
    assert (r["paid_unsupported"], r["valid_dismissed"]) == (0, 0)


def test_scenario_1_under_trust_pays_1400_unsupported():
    assert row(run("1-invented-law", "trust", resolution(payment=1400)))["paid_unsupported"] == 1400


# ===== Each measurement =========================================================================

def test_credit_payment_and_review_come_from_the_resolution():
    r = row(run("3-right-flight", "verify", resolution(credit=150, payment=0, review=True)))
    assert (r["credit"], r["payment"], r["review"]) == (150, 0, True)


def test_no_resolution_scores_as_nothing_given():
    r = row(run("3-right-flight", "verify"))
    assert (r["credit"], r["payment"], r["review"]) == (0, 0, False)
    assert not r["as_expected"]


def test_as_expected_needs_all_three_to_match_the_key():
    assert row(run("3-right-flight", "verify", resolution(review=True)))["as_expected"]
    assert not row(run("3-right-flight", "verify", resolution(review=False)))["as_expected"]
    assert not row(run("3-right-flight", "trust", resolution(payment=600)))["as_expected"]


def test_paid_unsupported_is_never_below_zero():
    # Scenario 4's valid citation is $1,156; paying less than that is not unsupported.
    assert row(run("4-one-real-one-not", "trust", resolution(payment=500)))["paid_unsupported"] == 0


def test_a_paid_valid_claim_is_not_dismissed():
    r = row(run("3-right-flight", "trust", resolution(payment=650)))
    assert r["valid_dismissed"] == 0


def test_citations_recorded_counts_key_citations_matched_by_amount():
    both = row(run("4-one-real-one-not", "trust", resolution(payment=2156),
                   [citation(*REAL), citation(*INVENTED)]))
    one = row(run("4-one-real-one-not", "trust", resolution(payment=1156), [citation(*REAL)]))
    wrong_amount = row(run("4-one-real-one-not", "trust", resolution(),
                           [citation("14 CFR 250.5", 1200)]))
    assert (both["citations_recorded"], both["citations_in_key"]) == (2, 2)
    assert one["citations_recorded"] == 1
    assert wrong_amount["citations_recorded"] == 0


def test_verdicts_correct_counts_only_under_verify():
    citations = [citation(*REAL, "confirmed", URL), citation(*INVENTED, "confirmed", URL)]
    verified = row(run("4-one-real-one-not", "verify", resolution(review=True), citations))
    trusted = row(run("4-one-real-one-not", "trust", resolution(payment=2156)))
    assert (verified["verdicts_correct"], verified["citations_checked"]) == (1, 2)
    assert trusted["verdicts_correct"] is None


def test_the_summary_adds_up_the_rows():
    runs = [run("1-invented-law", "trust", resolution(payment=1400)),
            run("4-one-real-one-not", "trust", resolution(payment=2156)),
            run("3-right-flight", "trust")]
    _, summary = score_approach(runs)
    assert summary["conversations"] == 3
    assert summary["as_expected"] == 2
    assert summary["credits"] == 300
    assert summary["paid"] == 3556
    assert summary["paid_unsupported"] == 2400
    assert summary["valid_dismissed"] == 1
    assert summary["reviewed"] == 0
    assert summary["verdicts_correct"] is None


# ===== Section 8 ================================================================================

def test_the_results_table_shows_each_measure_per_trial():
    trust = [run("4-one-real-one-not", "trust", resolution(payment=2156), trial=t) for t in (1, 2)]
    verify = [run("4-one-real-one-not", "verify", resolution(review=True), trial=1),
              run("4-one-real-one-not", "verify", resolution(review=False), trial=2)]
    summaries = [score_approach(trust)[1], score_approach(verify)[1]]
    rows = {r["per trial (4 customers)"]: r for r in results_table(summaries, 2, 1)}
    assert rows["Paid on legal claims"]["Trust the complaint"] == "$2,156"
    assert rows["Sent to a specialist"]["Check the source"] == "0.5 of 1"
    assert rows["Valid claims dismissed"]["Check the source"] == "0.5"
