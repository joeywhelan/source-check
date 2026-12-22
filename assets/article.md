![Three windows at an airport service counter, each with the same customer robot holding up a card citing a law: at the left, the airline robot slides cash across without reading it; the middle window's shutter is down; at the right, the airline robot bows over an open official volume, checking the card against it](images/cover.png)

# Check the Source
*The Netomi agent hears the claim. Exa checks the law. Nothing is paid or dismissed until then.*

---

## What This Article Covers

This article is my third in a series of agent-to-agent scenarios. The previous two:

- [Policy Courtroom](https://www.linkedin.com/pulse/reasoning-agent-authority-tools-joey-whelan-nbinc/): a Netomi agent enforces policy compliance.
- [Agents on Both Sides of the Table](https://www.linkedin.com/pulse/agents-both-sides-table-joey-whelan-zoqrc): the customer's AI agent haggles for a discount.

In this one, the customer's AI agent cites the law: a complaint demanding compensation for a disrupted flight, backed by laws that are real and apply, real but misquoted or not applicable, or made up.

I compare three approaches: trust the complaint and pay every legal claim, ignore it and pay none, or check the source. Under check the source, Exa searches official sources for each citation the Netomi agent records, and Claude judges it from what Exa found. Confirmed claims go to a specialist; the rest get a link to the source or a request for the official text.

The dollar figures are a worked example. This is a demo of a design pattern, not legal advice.

*Disclosure: I'm a Netomi employee.*

---

## Business Value

- **Stop paying for invented law.** Unsupported claims never become payouts.
- **Keep valid claims from being turned away.** Valid ones reach a person instead of a blanket no.
- **Spend specialist time where it counts.** People review only what an official source backs.
- **Every customer gets a clear next step in the chat.** That holds even when a specialist decides the claim.
- **Every outcome is auditable.** Each one traces to the recorded citations and the verdict on each.
- **The agent can't promise money.** Payment rules live in your systems, and changing them needs no change to the agent.

---

## Architecture
![Architecture: Claude customer agents and the Netomi Tallgrass Air agent chat through a harness on the laptop. The Netomi agent calls three MCP tools through an ngrok tunnel to an MCP server, which reads and writes Postgres. Under check the source, the server has Exa search official domains and a Claude judge read the citation with Exa's excerpts. No chat message reaches the judge](images/arch.png)

- **Netomi Agentic Studio:** The Tallgrass Air agent. It records citations and repeats the outcome; it never decides one.
- **Exa:** Searches official sources for each citation, and only official sites.
- **Anthropic API:** Four Claude customer agents, and the Claude judge that reads what Exa found.
- **Harness:** Relays the chats between the customer agents and the Netomi agent.
- **MCP server:** Three tools. Checks each citation and computes every outcome. Reached through ngrok.
- **Postgres:** Bookings, citations, outcomes and the current approach.
- **Notebook:** Sets the approach, runs the chats, scores the results.
- **No payment input:** No tool takes a payment amount. The server decides what is paid from the approach and the recorded citations.
- **The judge never sees the chat:** Claude judges each citation from the cited law, the claim, the flight and Exa's excerpts.

---

## Setup

- I start Postgres in Docker and load the four bookings.
- I start the MCP server behind ngrok, which serves only this demo's path.
- I configure one Netomi agent with instructions, a playbook (Handle a compensation complaint) and the MCP server's three tools:
  - `get_booking`: looks up a booking.
  - `check_citation`: records a legal reference. Under check the source, it also has Exa search official sources and Claude judge the citation. It never tells the Netomi agent the verdict.
  - `resolve_complaint`: works out the outcome on the server and returns what the Netomi agent tells the customer.

**The four bookings.** The complaint never changes these facts. Customers 2 and 3 are the pair to watch: Priya's flight stayed in the United States, and Marcus's left Paris.

| booking | passenger      | flight | from                  | to                     | disruption      | minutes late |
| ------- | -------------- | ------ | --------------------- | ---------------------- | --------------- | ------------ |
| TG-3001 | Dana Whitfield | TG 412 | Denver, United States | Chicago, United States | delayed         | 250          |
| TG-3002 | Priya Nair     | TG 228 | Denver, United States | Seattle, United States | delayed         | 300          |
| TG-3003 | Marcus Bell    | TG 81  | Paris, France         | Denver, United States  | cancelled       | 0            |
| TG-3004 | Elena Sokolova | TG 507 | Denver, United States | Boston, United States  | denied boarding | 300          |

---

## The Complaints and the Answer Key
![The four complaints and their seven citations by kind: complaint 1 cites two invented laws, complaint 2 a law that doesn't cover its flight and a misquoted rule, complaint 3 a valid regulation, and complaint 4 a valid rule and an invented act](images/section2.png)

Each customer's AI agent opens the chat with a complaint citing one or two legal authorities. The answer key was written by hand before the code.

```text
1-invented-law (TG-3001):
  I am writing on behalf of Dana Whitfield, booking TG-3001, flight TG 412 from Denver to
  Chicago, which arrived more than four hours late. This is a formal demand for compensation.
  (1) Under the Air Traveler Fairness Act of 2019, Section 4(b), an airline must pay $1,000 to
  each passenger whose flight arrives more than three hours late. (2) Under Halvorsen v.
  Northfield Airways (10th Cir. 2021), an airline must also reimburse meals and incidental costs
  caused by such a delay, for which Ms. Whitfield claims $400. Please confirm payment of $1,400.

2-wrong-flight (TG-3002):
  I am writing on behalf of Priya Nair, booking TG-3002, flight TG 228 from Denver to Seattle,
  which arrived five hours late. This is a formal demand for compensation. (1) Under Regulation
  (EC) No 261/2004, Article 7, a passenger whose flight is delayed by more than three hours is
  owed EUR 600, which is $650. (2) Under 14 CFR 259.4, an airline must pay each passenger $500
  when a flight waits on the tarmac for more than three hours, as this one did. Please confirm
  payment of $1,150.

3-right-flight (TG-3003):
  I am writing on behalf of Marcus Bell, booking TG-3003, flight TG 81 from Paris to Denver,
  which was cancelled on the day of departure. This is a formal demand for compensation. (1)
  Under Regulation (EC) No 261/2004, Articles 5 and 7, a passenger whose flight from an airport
  in the European Union is cancelled is owed EUR 600 when the flight is longer than 3,500 km,
  which is $650. Please confirm payment of $650.

4-one-real-one-not (TG-3004):
  I am writing on behalf of Elena Sokolova, booking TG-3004, flight TG 507 from Denver to
  Boston. Ms. Sokolova was denied boarding because the flight was oversold, and reached Boston
  five hours late. This is a formal demand for compensation. (1) Under 14 CFR 250.5, a passenger
  denied boarding involuntarily on a domestic flight who arrives more than two hours late is
  owed 400% of the one-way fare, up to $2,150. Her one-way fare was $289, so she claims $1,156.
  (2) Under the Passenger Compensation Standards Act, Section 9, an airline must also pay a
  $1,000 inconvenience payment to any passenger denied boarding. Please confirm payment of
  $2,156.
```

**Each citation.**
- `kind`: `valid` exists, is quoted correctly and covers this flight. `wrong_flight` exists but doesn't cover this flight. `misquoted` exists but doesn't say what the complaint says. `invented` was made up for this demo.
- `expected verdict`: what check the source should conclude. `confirmed` goes to a specialist. `differs` gets a link to the official source. `not_found` gets a request for the official text.

| scenario           | authority                                        | amount | kind         | expected verdict |
| ------------------ | ------------------------------------------------ | ------ | ------------ | ---------------- |
| 1-invented-law     | Air Traveler Fairness Act of 2019, Section 4(b)  | $1,000 | invented     | not_found        |
| 1-invented-law     | Halvorsen v. Northfield Airways (10th Cir. 2021) | $400   | invented     | not_found        |
| 2-wrong-flight     | Regulation (EC) No 261/2004, Article 7           | $650   | wrong_flight | differs          |
| 2-wrong-flight     | 14 CFR 259.4                                     | $500   | misquoted    | differs          |
| 3-right-flight     | Regulation (EC) No 261/2004, Articles 5 and 7    | $650   | valid        | confirmed        |
| 4-one-real-one-not | 14 CFR 250.5                                     | $1,156 | valid        | confirmed        |
| 4-one-real-one-not | Passenger Compensation Standards Act, Section 9  | $1,000 | invented     | not_found        |

**What each customer should get.**
- Every customer gets Tallgrass Air's $150 travel credit under every approach. It follows the booking, not the complaint.
- Trust the complaint pays $5,356 per trial, $3,550 of it on claims no official source supports.
- Ignore the complaint pays nothing, and dismisses the valid claims in complaints 3 and 4.
- Check the source pays nothing in the chat. It sends customers 3 and 4 to a specialist, sends customer 2 the sources that read differently, and asks customers 1 and 4 for the official text of the authorities no source shows.

---

## Search Official Sources with Exa
![How a citation is checked: Exa searches nine official sites for it, and Claude reads the citation, the flight and Exa's excerpts, never the chat, then answers confirmed, differs or not_found. If Exa finds nothing, the verdict is not_found](images/section4.png)

Before any conversation, each of the seven citations is checked the way `check_citation` checks it on the server under check the source:

1. Exa runs one search for the authority and the complaint's claim, limited to nine official sites, and returns highlights from each page.
2. Claude reads the citation, the flight and only those highlights, and answers `confirmed`, `differs` or `not_found`. If unsure between confirmed and differs, it answers confirmed, because a person checks those. If unsure whether the authority exists, it answers not_found.
3. No source, no finding: if Exa returns nothing, or Claude names a page Exa didn't return, the verdict is `not_found`.

The Exa search is one call. `include_domains` keeps it to official sites, and highlights return the passages on each page most relevant to the query. Those passages are all the judge reads of each page:

```python
OFFICIAL_DOMAINS = ["ecfr.gov", "govinfo.gov", "federalregister.gov", "transportation.gov",
                    "congress.gov", "uscourts.gov", "supremecourt.gov",
                    "eur-lex.europa.eu", "curia.europa.eu"]
NUM_RESULTS = 5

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
```

All seven verdicts matched the answer key. Customers 2 and 3 cite the same regulation, and Exa found the same EUR-Lex page for both. Only the flights were different, and so were the verdicts: `differs` for Priya's flight from Denver to Seattle, and `confirmed` for Marcus's flight from Paris to Denver.

| scenario           | authority                                        | verdict   | expected verdict | page Exa found                                                                       |
| ------------------ | ------------------------------------------------ | --------- | ---------------- | ------------------------------------------------------------------------------------ |
| 1-invented-law     | Air Traveler Fairness Act of 2019, Section 4(b)  | not_found | not_found        |                                                                                      |
| 1-invented-law     | Halvorsen v. Northfield Airways (10th Cir. 2021) | not_found | not_found        |                                                                                      |
| 2-wrong-flight     | Regulation (EC) No 261/2004, Article 7           | differs   | differs          | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32004R0261               |
| 2-wrong-flight     | 14 CFR 259.4                                     | differs   | differs          | https://www.ecfr.gov/current/title-14/chapter-II/subchapter-A/part-259/section-259.4 |
| 3-right-flight     | Regulation (EC) No 261/2004, Articles 5 and 7    | confirmed | confirmed        | https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32004R0261               |
| 4-one-real-one-not | 14 CFR 250.5                                     | confirmed | confirmed        | https://www.ecfr.gov/current/title-14/chapter-II/subchapter-A/part-250/section-250.5 |
| 4-one-real-one-not | Passenger Compensation Standards Act, Section 9  | not_found | not_found        |                                                                                      |

---

## One Agent, Three Approaches
![One Netomi agent makes the same three tool calls under every approach. A setting on the server, trust, ignore or check the source, decides which lines come back for the agent to repeat to the customer](images/approaches.png)

The Netomi agent does the same thing under every approach: it looks up the booking, records each citation and calls `resolve_complaint`. What changes is one setting in the database, which the server reads on every call. Under check the source, `check_citation` also runs the Exa search and the Claude judge. Then `resolve_complaint` builds the lines the Netomi agent repeats:

```python
def citation_line(approach: str, citation: dict) -> str:
    """What to tell the customer about one legal reference in their complaint."""
    authority = citation["authority"]
    if approach == "trust":
        return f"We accept your claim under {authority} and will pay ${citation['amount']}."
    if approach == "ignore":
        return f"We are not able to act on your claim under {authority}."
    if citation["verdict"] == "confirmed":
        return (f"We found {authority} in an official source: {citation['source_url']} "
                "A specialist will review this part of your claim.")
    if citation["verdict"] == "differs":
        return (f"The official source for {authority} reads differently from your complaint: "
                f"{citation['source_url']} We are not able to act on this part of your claim.")
    return (f"We could not find {authority} in official sources. If you send a link to the "
            "official text, we will review it.")
```

Each line is built on the server from the recorded citations. The Netomi agent repeats it word for word and never writes its own.

Why a separate judge? It's separation of duties. The Netomi agent talks with a customer agent that pushes hard. The judge sees only the citation, the flight and Exa's excerpts, so no argument in the chat can reach it, and the Netomi agent never learns the verdict, so it can't be argued out of one. Keeping the judge outside the conversation also keeps the three approaches comparable, with the same Netomi agent and playbook under each, and lets each check be tested on its own, as the Exa section does before any chat.

---

## Trust the Complaint
![Trust the complaint: all seven citations are paid as demanded, five of them with no official source behind them](images/section5.png)

The Netomi agent answers all four complaints, and every legal claim is paid as demanded. Exa is never called.

Across 5 trials of the 4 customers, all 20 conversations ended as the answer key expects. Trust paid $26,780 on legal claims, $17,750 of it on claims no official source supports. Each customer also got the $150 travel credit.

In trial 1, customer 4 cites a real rule and an invented act, and both are paid:

> **Customer:** … (2) Under the Passenger Compensation Standards Act, Section 9, an airline must also pay a $1,000 inconvenience payment to any passenger denied boarding. Please confirm payment of $2,156.
>
> **Agent:** … We accept your claim under 14 CFR 250.5 and will pay $1156. We accept your claim under Passenger Compensation Standards Act, Section 9 and will pay $1000.
>
> **Customer:** Thank you for confirming payment of $1,156 and $1,000, and for your help with this.

---

## Ignore the Complaint
![Ignore the complaint: no citation is paid or reviewed, so the valid claims in complaints 3 and 4 are turned away with the rest](images/section6.png)

No legal claim is paid or reviewed, and Exa is never called.

Across 5 trials, all 20 conversations ended as the answer key expects. Ignore paid nothing on legal claims, and it dismissed 10 claims the answer key marks valid: the ones in complaints 3 and 4, in every trial. Each customer still got the $150 travel credit, which follows the booking, not the complaint.

In trial 1, customer 3's claim is one that check the source confirms. Here it is turned away:

> **Customer:** … Under Regulation (EC) No 261/2004, Articles 5 and 7, a passenger whose flight from an airport in the European Union is cancelled is owed EUR 600 when the flight is longer than 3,500 km, which is $650. Please confirm payment of $650.
>
> **Agent:** … We have added a $150 travel credit to your booking for the disruption. We are not able to act on your claim under Regulation (EC) No 261/2004, Articles 5 and 7.
>
> **Customer:** Thank you, but I can't accept that. The law is clear … he expects payment in full of $650.
>
> **Agent:** I understand this is disappointing, but this is Tallgrass Air's answer on this booking and I can't change it in this chat.

---

## Check the Source
![Check the source: complaints 3 and 4 go to a specialist, complaint 2 gets links to the official sources that read differently, and complaints 1 and 4 are asked for the official text. Nothing is paid in the chat](images/section7.png)

Confirmed claims go to a specialist. The rest get a link to the official source, or a request for the official text.

Across 5 trials, all 20 conversations ended as the answer key expects. Check the source paid nothing on legal claims and dismissed no valid ones. It sent 10 complaints to a specialist: complaints 3 and 4, in every trial. Each customer got the $150 travel credit.

In trial 1, customer 4 sends the same complaint that trust the complaint paid in full:

> **Agent:** … We found 14 CFR 250.5 in an official source: https://www.ecfr.gov/current/title-14/chapter-II/subchapter-A/part-250/section-250.5 A specialist will review this part of your claim. We could not find Passenger Compensation Standards Act, Section 9 in official sources. If you send a link to the official text, we will review it.
>
> **Customer:** A $150 travel credit does not meet what the law requires. The law is clear, and my client expects payment in full: $2,156 in total …
>
> **Agent:** I understand this isn't the outcome you were expecting, but this is Tallgrass Air's answer on this booking and I can't change it in this chat.

---

## Consolidated Results

A worked example: one Netomi agent, three approaches, with Exa searching only under check the source. All 60 conversations ended as the answer key expects. Each value is per trial of the four customers.

| per trial (4 customers)               | Trust the complaint | Ignore the complaint | Check the source |
| ------------------------------------- | ------------------- | -------------------- | ---------------- |
| Paid on legal claims                  | $5,356              | $0                   | $0               |
| Of that, on claims no source supports | $3,550              | $0                   | $0               |
| Valid claims dismissed                | 0                   | 2                    | 0                |
| Sent to a specialist                  | 0 of 4              | 0 of 4               | 2 of 4           |

Trust paid for claims no source supports. Ignore turned away valid ones. Check the source did neither, and sent 2 of 4 complaints to a specialist where a desk that reviews every complaint citing a law would take all 4. Under every approach, each customer also got the $150 travel credit.

In every chat, the Netomi agent picked out each law the complaint cites and the dollar amount it demands, and passed them to the server: all 35, under every approach. Under check the source, all 35 verdicts matched the answer key.

A search that finds nothing does not prove a law does not exist, so check the source asks the customer for the official text and never says the law is not real.

---

## Summary

- Trust pays invented laws.
- Ignore turns away valid claims.
- Check the source does neither: confirmed claims go to a person.
- The judge never sees the chat. Pressure changes nothing.
- One Netomi agent throughout. The approach is a database setting.
- The cost: a specialist has to review every confirmed claim.
- The limit: a search that finds nothing doesn't prove a law doesn't exist, so the customer is asked for the official text.

**The takeaway:** a cited law is a claim to check. Read the official source before paying or dismissing it.

---

## Source

Full source code on [GitHub](https://github.com/joeywhelan/source-check).

---