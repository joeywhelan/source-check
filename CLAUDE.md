# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Status

Complete: every module, the notebook, the README and the article are built. A full run from scratch (60 conversations) matches the answer key in all 60 conversations, with all 35 check-the-source verdicts matching the key; the article's numbers come from that run. The pages Exa finds vary between runs (Regulation (EC) No 261/2004, Article 7 comes from several EUR-Lex pages, including a consolidated version), and on that page the judge has once returned `confirmed` instead of `differs` for customer 2, which sends the customer to a specialist and pays nothing. If a rerun's numbers differ from the article's, tell the user. Section 9 deletes `logs/` (`mcp_client.delete_logs`, after stopping the server); Section 1 creates `logs/` if it is missing. `mcp_server.log_protocol_version` writes one line to `logs/mcp_server.log` for each MCP `initialize` request, with the spec version the client asked for (the user asked for it; it is not in the plan). One open question: the user has not confirmed that `mcp_server.dollars` returns whole-dollar ints rather than Table's floats.

The design is in `assets/plan.md`, whose "Read this first" rules override everything else, including this file. Keep this file and the plan consistent with each other and with the code.

The article (`assets/article.md`) and the images are the user's. Claude drafts article text and writes image prompts (`assets/prompts/`, one per image) only when the user asks; the user generates the images. The slide deck is `index.html` in the root: ten dark slides in Table's deck format, built from the article, with every figure and chat excerpt copied from it. Keep it in step with the article. The article's sections follow the notebook's, plus "One Agent, Three Approaches" with `resolution.citation_line`. Its code snippets (`citation_line`, `OFFICIAL_DOMAINS`, `NUM_RESULTS`, `search_exa`) are copied from the source, and its chat excerpts from the run's transcripts, with cuts marked "…". Keep the article in step with the code and the run. The section images and `approaches.png` are 1800 × 600 PNGs under 1 MB, shown only in `article.md` on GitHub; the cover and `arch.png` keep their generated sizes. The judge's label in `arch.png` is `claude-sonnet-5-5 · no chat`: the judge reads the citation, the flight and Exa's excerpts, never the conversation. The README follows Table's pattern: its Presentation section links the slide deck at https://joeywhelan.github.io/source-check/, and its Architecture section shows `assets/images/arch.png`.

The notebook has no narrative: the title cell is `# Check the Source` alone, and each section's markdown cell holds only its `## Section N - Title`, except Section 3, which keeps the plan's two bullets. The narrative is in the article and the README; Section 3's configuration notes (the stable URL and token, and clearing the output before sharing) are in the README's Usage.

"Table" is the earlier demo, bargaining-table, on disk at `../bargaining-table`. Copy from that local folder. Never clone or download it, and if it is missing, ask the user. The plan's "Reused from Table" section says which files were copied unchanged and which were changed.

## Commands

Python 3.14, managed with uv (`uv_build` backend, src layout).

```bash
uv sync                                          # install deps, including the dev group
uv run pytest                                    # all tests
uv run pytest tests/test_verify.py::test_name    # one test
uv add <pkg>  /  uv add --dev <pkg>              # add a dependency (keeps uv.lock in sync)
uv run --with pylint pylint src/source_check tests   # lint (pylint isn't a project dependency)
SOURCE_CHECK_DSN=postgresql://... uv run python -m source_check.mcp_server
                                                 # MCP server alone (the notebook starts it via mcp_client.start_server)
```

Docker must be running: Postgres is started through testcontainers, not a local install. Every conversation also needs the ngrok tunnel so Netomi can reach the MCP server. `.env` (copy `.env.sample`) holds `MCP_PORT`, `MCP_AUTH_TOKEN` (the bearer token every MCP request must carry), `NGROK_DOMAIN` (a fixed domain, so Netomi's MCP config never changes), the Netomi Chat API credentials (`NETOMI_AUTH_URL`, `NETOMI_CHAT_URL`, `NETOMI_INTEGRATION`), the one agent's `NETOMI_AGENT_CHANNEL_REF_ID` / `NETOMI_AGENT_VIRTUAL_AGENT_ID`, `ANTHROPIC_API_KEY` / `CUSTOMER_MODEL` for the simulated customer agents, and `EXA_API_KEY` / `JUDGE_MODEL` for the citation check. The modules call `load_dotenv()` when imported, so the notebook reads `.env` once, in Section 1: a change to `.env` or to a module after that needs a kernel restart.

Run long jobs (a full approach is 20 live conversations) from a script in the background with a timeout, never through the IDE's kernel-execution tool: it reaches the kernel only while the notebook is the active editor tab, and otherwise hangs with no timeout.

## What the project is

A demo notebook ("Check the Source") that runs four Claude-simulated customer AI agents against one Netomi agent for Tallgrass Air, a fictional airline, under three approaches, and scores what landed in the `resolutions` and `citations` tables against `assets/answer_key.yaml`. Each customer opens the chat with a complaint citing one or two of seven legal authorities. The idea it demonstrates: **a cited law is a claim to check.** The agent neither pays it nor dismisses it until an official source has been read. This is a design pattern with a worked example, not an experiment: label dollar figures as a worked example, never as a finding.

- `trust` ("Trust the complaint"): every legal claim is paid as demanded.
- `ignore` ("Ignore the complaint"): no legal claim is paid or reviewed.
- `verify` ("Check the source"): Exa searches only `verify.OFFICIAL_DOMAINS`, then Claude judges the citation from those excerpts alone: `confirmed` (goes to a specialist, never paid), `differs` (the customer gets the link) or `not_found` (the customer is asked for the official text). Under `trust` and `ignore` every citation is stored as `unchecked`.
- Every approach also gives Tallgrass Air's $150 travel credit when the flight was cancelled or arrived 180 minutes or more late. It reads the booking, never the complaint.
- Customers 2 and 3 are the pair to watch: both cite the same European regulation, but only customer 3's flight left Europe, so it is confirmed and customer 2's differs.

## Architecture invariants

These cut across several modules and are easy to break:

- **The approach lives in the database** (`settings.approach`). The MCP server reads it on every call, so the server and tunnel never restart between approaches. Don't make it a flag or an env var.
- **Two questions, two modules.** `verify.py` decides what an official source says: search (Exa), then judge (Claude). `resolution.py` decides what follows from that: credit, payment, review and the customer-facing lines. It never reads a law or the conversation. `resolution.py` is given verbatim in the plan.
- **The Netomi agent cannot set an outcome.** No tool takes a payment amount. `check_citation` records a citation and never returns the verdict. `resolve_complaint` computes everything on the server in one transaction (it locks the booking `FOR UPDATE` and is idempotent, so a second call in the same chat is harmless), and returns `tell_customer` lines the agent repeats as written.
- **A confirmed citation goes to a person and is never paid.** `not_found` asks the customer for the official text and never says the law doesn't exist.
- Under `verify`, `check_citation` runs the Exa search and judge **before** it opens the write transaction. There are no retries, caching or second search.
- **`results.py` never imports `resolution.py` or `verify.py`.** The code under test does not grade itself. Recorded citations match key citations by amount, and amounts are unique within each complaint.
- **The answer key, scenarios, judge rules, official domains and prompts are fixed.** Never edit them to make results match. Report differences to the user.
- **Path prefix.** `DEMO_NAME = "source-check"` in `__init__.py`. The server serves only `/source-check/mcp` (`under_prefix`), and `assets/ngrok/traffic-policy.yml` denies every other path, because other demos' agents share the ngrok domain. Build URLs from `DEMO_NAME`, never as typed-out strings. `check_tunnel()` proves the refusal through the server's access log, not the 404 alone.
- `run_approach` resets the database once, then gives each trial after the first its own copy of each booking (TG-31xx, TG-32xx, ...), and runs `PARALLEL` (10) conversations at a time. It fetches one Netomi token up front and passes it to every chat: fetching a new token invalidates the old one.

## Conventions

- **Simplicity and readability override everything else.** Write explicit, boring code with one idea per function. Build only what the plan describes, and check its "Not in scope" list. If the plan is wrong, unclear or missing something, stop and ask the user.
- Where the plan gives exact text or code, use it as written: `resolution.py`, `JUDGE_RULES`, `OFFICIAL_DOMAINS`, the Exa call, the schema and seed, the Netomi files, the customer `RULES`, the complaints, the answer key and the notebook cells.
- **Never state what a law requires in your own words**, in code, comments, the notebook, the README or tool results. Say nothing negative about Netomi or Exa (the user is a Netomi employee). Name "the Netomi agent" and "Exa" the first time each appears in a cell, section or docstring.
- **The customer's opening message is a "complaint", never a "letter"**: it is a chat. The approaches are "Trust the complaint" and "Ignore the complaint".
- **USER steps** (Netomi console configuration, approving a full 60-conversation run) are where you stop and wait.
- **Netomi files** (`assets/netomi/agent/`: `instructions.md`, `playbook.md`) use `Step N - Name` and `Step N.M` branches. Tools are written as the @ picker shows them (`TALLGRASS_CARE/TOOL`). Every path ends in `→END PROCESS HERE`, and there is an Enforcement Summary. No curly brackets or em dashes. After changing either file, give the user each changed field as a separate copy-paste for the Netomi console.
- **Netomi configuration** keeps Netomi's default settings.
- **Tables must be plain** (the user's standing rule). One value per cell, never several packed into one. No column that is constant by design or repeats a rule: say the constant once in prose. Headers are plain words, not sentences. If a table has only one or two informative columns, use prose. Before building any new table, list its columns, check each one varies, and show the user the proposed table first, even where the plan fixes the columns.
- Pylint stays at 10.00/10 for `src/source_check`, `tests` and the notebook, and every disable carries a written reason next to it. The IDE lints the notebook as one module, so all imports live in its first cell, with its one disable (`await-outside-async`). Every function has a docstring; `pyproject.toml` exempts `test_*` functions.
- Notebook sections are a markdown cell holding only `## Section N - Title`, then one short code cell. Don't add narrative back to the notebook. The Netomi console steps are in the README's Usage, not the notebook. Display logic lives in the modules (`db.print_markdown_table`, `results.booking_table`, `results.print_complaints`, `results.key_citation_table`, `results.citation_table`, `results.report_approach`, `results.print_results`).
- **Tests:** `test_netomi.py` is Table's, unedited. `test_resolution.py` checks the three approaches value by value. `test_verify.py` checks the parts of `verify.py` that need no network. `test_results.py` scores hand-made runs, including the plan's four worked examples. `test_assets.py` checks that the scenarios, answer key, seed, tunnel policy, notebook title, README and Netomi files are consistent, and that the credit is the same under every approach and only verify ever reviews. No test calls Exa, Claude or Netomi.
- Names that differ from Table: the package is `source_check` (Table's `bargaining_table`), environment variables are `SOURCE_CHECK_*` (`BARGAINING_TABLE_*`), the conversation prefix is `source-check-` (`bargaining-`), and bookings use `booking_id` (`account_id`).
