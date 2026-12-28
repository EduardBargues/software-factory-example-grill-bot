# Glossary — software-factory-example-grill-bot

Repo-specific vocabulary. Shared, repo-independent factory vocabulary lives in the hub's
[`GLOSSARY.md`](../software-factory-example-home-repo/GLOSSARY.md) (see the hub's
`GLOSSARY-MAP.md`) — **grilling session** and **frontier** are defined there. Add only
terms unique to this repo. Tests assert in these words (see `CODING_STANDARDS.md`).

## Slack grilling

- **Opener** — the root message the bot posts to start a session; its `ts` is the grilling session's thread id. Carries the issue link and the "mention me to answer" note. _Avoid: root message, starter._
- **Mention** — an `@`-reference to the bot in a message. The bot's **only** trigger — it reacts to nothing else. _Avoid: tag, ping._
- **Answer** — a message in a grilling session's thread that **mentions** the bot; its text, once the mention is stripped, is a human's response. A mention is what **triggers** a **turn**. _Avoid: reply (collides with Slack's thread-reply)._
- **Turn** — one pass of the bot answering in a **grilling session**: it **resumes** the session with the human's new answer and posts the single reply. Stateful — the session keeps the whole conversation, so a turn sends only the new answer (plus a note from the bot on whether an open **proposed design** was approved), never a rebuilt transcript. _Avoid: round (a grilling-skill batch of questions), response, invocation._
- **Reference** — text in a **turn**'s reply that points at an issue, a PR or a line of code; the bot renders it as a Slack link. _Avoid: citation, mention (a **mention** is an `@`)._
- **Nudge** — the short reply the bot gives to an empty **mention** (a message that is just its name): "mention me again with your answer." _Avoid: reminder._
- **Session registry** — the in-process **list of grilling sessions** (one per active grilling); each links a Slack thread, a GitHub issue, and a resumable Claude session (the `GrillingSession` object). A mention is handled only if its thread matches a session in the registry. _Avoid: session store, thread map._
- **Escalation** — a GitHub issue that has asked for a grilling session (flagged for the bot to pick up, per home-repo ADR-0005). The poll detects escalations across the child repos; **opening** one starts its grilling session. _Avoid: ticket, request, needs-a-human issue._
- **Proposed design** — the design of a **one-way door** (hub glossary) that a **turn**'s reply shows under `## Design to approve: <door>`. The bot asks for a yes, a no or feedback on it. It stays open until the next **answer**. _Avoid: draft, pending design._
- **Approved design** — a **proposed design** an **approver** answered with a bare `yes`. The bot records it in the issue's body, between `<!-- one-way-door:approved -->` and `<!-- /one-way-door:approved -->`, under `## Approved design: <door>`, with the date and the Slack user who approved it. One record per one-way door: approving a door again replaces its record. _Avoid: sign-off._
- **Approver** — a Slack user listed in `GRILL_APPROVERS`, the only people whose `yes` approves a **proposed design**. Anyone in the thread can still give feedback or say no. _Avoid: owner, reviewer._
