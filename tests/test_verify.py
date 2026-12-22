"""The parts of verify.py that need no network: Exa and Claude are replaced by stand-ins."""

from source_check import verify

SOURCES = [{"url": "https://www.ecfr.gov/one", "title": "One", "text": "first excerpt"},
           {"url": "https://www.ecfr.gov/two", "title": "Two", "text": "second excerpt"}]


def booking(disruption: str, delay_minutes: int) -> dict:
    """A booking for TG 412, Denver to Chicago, with this disruption."""
    return {"flight": "TG 412", "origin": "Denver, United States",
            "destination": "Chicago, United States", "disruption": disruption,
            "delay_minutes": delay_minutes}


def test_flight_text_for_a_delay():
    assert verify.flight_text(booking("delayed", 250)) == (
        "Flight TG 412 from Denver, United States to Chicago, United States. "
        "It arrived 250 minutes late.")


def test_flight_text_for_a_cancellation():
    assert verify.flight_text(booking("cancelled", 0)) == (
        "Flight TG 412 from Denver, United States to Chicago, United States. It was cancelled.")


def test_flight_text_for_denied_boarding():
    assert verify.flight_text(booking("denied_boarding", 300)) == (
        "Flight TG 412 from Denver, United States to Chicago, United States. "
        "The passenger was denied boarding and arrived 300 minutes late.")


def test_no_sources_is_not_found_without_calling_the_judge(monkeypatch):
    def judge(*_args):
        raise AssertionError("the judge must not be called")

    monkeypatch.setattr(verify, "search_exa", lambda _authority, _claim: [])
    monkeypatch.setattr(verify, "judge", judge)
    assert verify.verify_citation("Act", "claim", "flight") == \
        {"verdict": "not_found", "source_url": None, "excerpt": None}


def test_a_source_number_out_of_range_is_not_found(monkeypatch):
    monkeypatch.setattr(verify, "search_exa", lambda _authority, _claim: SOURCES)
    monkeypatch.setattr(verify, "judge", lambda *_args: {
        "verdict": "confirmed", "source_number": 3, "quote": "words"})
    assert verify.verify_citation("Act", "claim", "flight")["verdict"] == "not_found"


def test_a_valid_source_number_gives_that_sources_url(monkeypatch):
    monkeypatch.setattr(verify, "search_exa", lambda _authority, _claim: SOURCES)
    monkeypatch.setattr(verify, "judge", lambda *_args: {
        "verdict": "differs", "source_number": 2, "quote": "words"})
    assert verify.verify_citation("Act", "claim", "flight") == \
        {"verdict": "differs", "source_url": "https://www.ecfr.gov/two", "excerpt": "words"}
