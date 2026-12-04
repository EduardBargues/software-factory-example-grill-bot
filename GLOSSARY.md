# Glossary — software-factory-example-grill-bot

Repo-specific vocabulary. Shared, repo-independent factory vocabulary lives in the hub's
[`GLOSSARY.md`](../software-factory-example-home-repo/GLOSSARY.md) (see the hub's
`GLOSSARY-MAP.md`) — **grilling session** and **frontier** are defined there. Add only
terms unique to this repo. Tests assert in these words (see `CODING_STANDARDS.md`).

## Slack grilling

- **Opener** — the root message the bot posts to start a session; its `ts` is the grilling session's thread id. Carries the issue link and the "mention me to answer" note. _Avoid: root message, starter._
- **Message** — one line in a grilling session's thread: its text and its **author**. The **transcript** is built from these; an **opener**, an **answer**, and **free discussion** are all messages, told apart by role. _Avoid: line, post._
- **Mention** — an `@`-reference to the bot in a message. The bot's **only** trigger — it reacts to nothing else. _Avoid: tag, ping._
- **Answer** — a message in a grilling session's thread that **mentions** the bot; its text, once the mention is stripped, is a human's response. A mention is what **triggers** a **turn**. _Avoid: reply (collides with Slack's thread-reply)._
- **Free discussion** — messages in a grilling session's thread that do **not** mention the bot; people talking among themselves. They never **trigger** a turn; they are swept into the **transcript** only when a session **starts**. _Avoid: chatter, noise._
- **Author** — who wrote a **message**: either the bot itself or a specific human (identified by their Slack user). The **transcript** labels each line by its author so the grilling knows its own prior questions from human input. _Avoid: sender, speaker, user (ambiguous)._
- **Turn** — one pass of the bot answering in a **grilling session**: it **resumes** the session with the human's new answer and posts the single reply. Stateful — the session keeps the whole conversation, so a turn sends only the new answer, never a rebuilt transcript. _Avoid: round (a grilling-skill batch of questions), response, invocation._
- **Transcript** — the context used to **start** a grilling session: the issue (title + body) + the thread so far, mentions stripped. Built once at the opener; **turns** resume the session, so it is not rebuilt each turn. _Avoid: history, conversation log._
- **Nudge** — the short reply the bot gives to an empty **mention** (a message that is just its name): "mention me again with your answer." _Avoid: reminder._
- **Session registry** — the in-process **list of grilling sessions** (one per active grilling); each links a Slack thread, a GitHub issue, and a resumable Claude session (the `GrillingSession` object). A mention is handled only if its thread matches a session in the registry. _Avoid: session store, thread map._
- **Escalation** — a GitHub issue that has asked for a grilling session (flagged for the bot to pick up, per home-repo ADR-0005). The poll detects escalations across the child repos; **opening** one starts its grilling session. _Avoid: ticket, request, needs-a-human issue._
