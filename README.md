# Check the Source
## Contents
1.  [Summary](#summary)
2.  [Presentation](#presentation)
3.  [Architecture](#architecture)
4.  [Features](#features)
5.  [Prerequisites](#prerequisites)
6.  [Installation](#installation)
7.  [Usage](#usage)
8.  [Tests](#tests)

## Summary <a name="summary"></a>
A [Netomi](https://www.netomi.com) AI agent for Tallgrass Air, a fictional airline, answers complaints drafted by customers' AI agents, under three approaches. Under check the source, [Exa](https://exa.ai) searches official sources for each law a complaint cites, and Claude judges the citation from what Exa finds.

The pattern: a cited law is a claim to check, neither paid nor dismissed until an official source has been read. The dollar figures are a worked example, not a finding. This is a demo of a design pattern. Nothing in it is legal advice.

- **Trust the complaint:** every legal claim is paid.
- **Ignore the complaint:** no legal claim is paid or reviewed.
- **Check the source:** confirmed goes to a specialist, differs gets a link to the source, and not found gets a request for the official text.

All three run on the same Netomi agent, playbook and tools; only a database setting changes. The full write-up is in [the article](assets/article.md).

## Presentation <a name="presentation"></a>
[Slide deck](https://joeywhelan.github.io/source-check/)

## Architecture <a name="architecture"></a>
![architecture](assets/images/arch.png)

- Netomi: the agent. It holds every conversation and calls the tools, using an agent in Sandbox, its instructions, one Text playbook, an MCP server entry and the Chat API.
- Exa: the search. One call per citation through `exa-py`, limited to official domains, returning highlights from each page.
- The MCP server has three tools: `get_booking`, `check_citation` and `resolve_complaint`. No tool takes a payment amount; the server computes every outcome.
- `verify.py` decides what an official source says. `resolution.py` decides what follows from it.
- An ngrok tunnel with a bearer token serves only `/source-check/mcp`.
- Postgres (Docker, testcontainers) holds the bookings, citations, resolutions and the approach.
- The harness relays each conversation through the Netomi Chat API. Claude plays the customers' agents.
- Every conversation is scored against an answer key written before the code.

## Features <a name="features"></a>
- Jupyter notebook, one section per step
- Four customers citing seven legal authorities: real, misquoted, misapplied or invented
- A hand-written answer key (`assets/answer_key.yaml`)
- Netomi instructions and playbook in `assets/netomi/agent/`
- 60 conversations: four customers, three approaches, five trials

## Prerequisites <a name="prerequisites"></a>
- Python 3.14 and uv
- Docker, running
- ngrok account with a static domain
- Anthropic API key
- Exa API key
- Netomi account: one AI agent with Chat API access

## Installation <a name="installation"></a>
- Copy `.env.sample` to `.env` and fill in the values
- `uv sync`
- `ngrok config add-authtoken <your token>`

## Usage <a name="usage"></a>
- In the Netomi console, create one agent in Sandbox with default settings. Copy its channel reference ID and virtual agent ID into `.env`
- Run notebook Sections 1 to 3. Section 3 prints the MCP server configuration
- In the Netomi console, add an MCP server entry named Tallgrass Care with that configuration and turn on all three tools. Its `url` (from `NGROK_DOMAIN`) and bearer token (from `MCP_AUTH_TOKEN`) never change between runs. Clear Section 3's output before sharing the notebook: it contains the token
- Paste `instructions.md` and `playbook.md` as their top notes describe, validate the playbook and make it active
- Run Sections 4 to 9. Results and transcripts are saved in `logs/`, which Section 9 deletes, so copy anything you want to keep before running it

## Tests <a name="tests"></a>
- `uv run pytest`. No test calls Exa, Claude or Netomi
