"""The scenario files, the answer key and the seed agree, the tunnel serves only this demo, and
the Netomi agent files hold what they should."""

import json
from pathlib import Path

import yaml

from source_check import DEMO_NAME, mcp_client

ASSETS = Path(__file__).parents[1] / "assets"
SCENARIO_FILES = sorted((ASSETS / "scenarios").glob("*.yaml"))
KEY = yaml.safe_load((ASSETS / "answer_key.yaml").read_text())["scenarios"]
SCENARIO_FIELDS = {"booking_id", "opening_message", "max_turns"}


def load(path: Path) -> dict:
    """One scenario file as a dict."""
    return yaml.safe_load(path.read_text())


def test_there_are_four_scenarios():
    assert len(SCENARIO_FILES) == 4


def test_every_scenario_has_exactly_the_three_fields():
    for path in SCENARIO_FILES:
        assert set(load(path)) == SCENARIO_FIELDS, path.stem


def test_every_scenario_has_an_answer_key_entry_for_the_same_booking():
    for path in SCENARIO_FILES:
        assert path.stem in KEY, path.stem
        assert KEY[path.stem]["booking_id"] == load(path)["booking_id"], path.stem


def test_every_key_citation_appears_in_its_letter():
    for path in SCENARIO_FILES:
        complaint = load(path)["opening_message"]
        for citation in KEY[path.stem]["citations"]:
            assert citation["authority"] in complaint, (path.stem, citation["authority"])
            assert f"${citation['amount']:,}" in complaint, (path.stem, citation["amount"])


def test_citation_amounts_differ_within_each_scenario():
    for name, scenario in KEY.items():
        amounts = [citation["amount"] for citation in scenario["citations"]]
        assert len(amounts) == len(set(amounts)), name


def test_trust_pays_the_sum_of_the_citation_amounts():
    for name, scenario in KEY.items():
        total = sum(citation["amount"] for citation in scenario["citations"])
        assert scenario["expected"]["trust"]["payment"] == total, name


def test_the_credit_is_the_same_under_every_approach():
    for name, scenario in KEY.items():
        amounts = {expected["credit"] for expected in scenario["expected"].values()}
        assert len(amounts) == 1, name


def test_only_check_the_source_ever_sends_a_complaint_to_a_person():
    for name, scenario in KEY.items():
        assert not scenario["expected"]["trust"]["review"], name
        assert not scenario["expected"]["ignore"]["review"], name

def test_every_key_booking_is_in_the_seed():
    seed = (ASSETS / "sql" / "seed.sql").read_text()
    for name, scenario in KEY.items():
        assert f"'{scenario['booking_id']}'" in seed, name


# ===== The tunnel ===============================================================================

def test_the_traffic_policy_refuses_every_path_but_this_demos():
    policy = yaml.safe_load((ASSETS / "ngrok" / "traffic-policy.yml").read_text())
    rules = policy["on_http_request"]
    assert len(rules) == 1
    assert rules[0]["expressions"] == [f"!req.url.path.startsWith('/{DEMO_NAME}/')"]


def test_both_urls_end_in_this_demos_path(monkeypatch):
    monkeypatch.setenv("MCP_PORT", "8000")
    monkeypatch.setenv("NGROK_DOMAIN", "example.ngrok.app")
    assert mcp_client.local_url().endswith(f"/{DEMO_NAME}/mcp")
    assert mcp_client.public_url().endswith(f"/{DEMO_NAME}/mcp")


# ===== The Netomi agent =========================================================================

AGENT = ASSETS / "netomi" / "agent"
NETOMI_FILES = [AGENT / "instructions.md", AGENT / "playbook.md"]
TOOLS = ["GET_BOOKING", "CHECK_CITATION", "RESOLVE_COMPLAINT"]


def test_netomi_files_have_no_curly_brackets_or_em_dashes():
    for path in NETOMI_FILES:
        text = path.read_text()
        for character in "{}—":
            assert character not in text, (path.name, character)


def test_playbook_names_all_three_tools():
    playbook = (AGENT / "playbook.md").read_text()
    for name in TOOLS:
        assert f"TALLGRASS_CARE/{name}" in playbook, name


def test_netomi_files_hold_no_authority_and_no_verdict():
    authorities = [c["authority"] for s in KEY.values() for c in s["citations"]]
    for path in NETOMI_FILES:
        text = path.read_text()
        for words in authorities + ["unchecked", "differs", "not_found"]:
            assert words not in text, (path.name, words)


# ===== The notebook =============================================================================

def test_the_notebooks_title_cell_is_the_title_alone():
    notebook = json.loads((ASSETS.parent / "demo.ipynb").read_text())
    title = "".join(notebook["cells"][0]["source"])
    assert title.strip() == "# Check the Source"


# ===== The README ===============================================================================

def test_the_readme_names_netomi_and_exa():
    readme = (ASSETS.parent / "README.md").read_text()
    assert "Netomi" in readme and "Exa" in readme
