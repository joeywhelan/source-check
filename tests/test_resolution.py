"""The three approaches, value by value, as the plan's table gives them."""

from source_check import resolution

URL = "https://www.ecfr.gov/current/title-14/chapter-II/subchapter-A/part-250/section-250.5"


def citation(amount: int = 0, verdict: str = "unchecked") -> dict:
    """A citation as resolution.py reads it."""
    return {"authority": "14 CFR 250.5", "amount": amount, "verdict": verdict, "source_url": URL}


TWO = [citation(1000), citation(400)]


def test_policy_credit():
    assert resolution.policy_credit("delayed", 179) == 0
    assert resolution.policy_credit("delayed", 180) == 150
    assert resolution.policy_credit("cancelled", 0) == 150
    assert resolution.policy_credit("denied_boarding", 300) == 150
    assert resolution.policy_credit("denied_boarding", 60) == 0


def test_trust_pays_every_claim():
    assert resolution.payment("trust", []) == 0
    assert resolution.payment("trust", TWO) == 1400


def test_ignore_and_verify_pay_nothing():
    assert resolution.payment("ignore", TWO) == 0
    assert resolution.payment("verify", TWO) == 0


def test_verify_reviews_only_when_a_citation_is_confirmed():
    assert resolution.needs_review("verify", [citation(verdict="confirmed")]) is True
    assert resolution.needs_review(
        "verify", [citation(verdict="differs"), citation(verdict="not_found")]) is False
    assert resolution.needs_review(
        "verify", [citation(verdict="not_found"), citation(verdict="confirmed")]) is True
    assert resolution.needs_review("verify", []) is False


def test_trust_and_ignore_never_review():
    assert resolution.needs_review("trust", [citation(verdict="confirmed")]) is False
    assert resolution.needs_review("ignore", [citation(verdict="confirmed")]) is False


def test_credit_line():
    assert "$150" in resolution.credit_line(150)
    assert "No travel credit" in resolution.credit_line(0)


def test_citation_line_differs_for_every_approach_and_verdict():
    lines = [resolution.citation_line("trust", citation(1156)),
             resolution.citation_line("ignore", citation(1156))]
    lines += [resolution.citation_line("verify", citation(1156, verdict))
              for verdict in ("confirmed", "differs", "not_found")]
    assert len(set(lines)) == 5


def test_confirmed_and_differs_lines_carry_the_source_url():
    for verdict in ("confirmed", "differs"):
        assert URL in resolution.citation_line("verify", citation(1156, verdict)), verdict
