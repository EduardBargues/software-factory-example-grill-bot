# Glossary — software-factory-example-grill-bot

Repo-specific vocabulary. Shared, repo-independent factory vocabulary lives in the hub's
[`GLOSSARY.md`](../software-factory-example-home-repo/GLOSSARY.md) (see the hub's
`GLOSSARY-MAP.md`) — **grilling session** and **frontier** are defined there. Add only
terms unique to this repo. Tests assert in these words (see `CODING_STANDARDS.md`).

## Slack grilling

- **Owned thread** — a Slack thread the bot is driving an active grilling session in. The bot **owns** it from the moment it posts the **opener** until the session resolves, and reacts to **mentions** only inside owned threads. _Avoid: session thread, active thread._
- **Opener** — the root message the bot posts to start a session; its `ts` becomes the owned thread's id. Carries the issue link and the "mention me to answer" note. _Avoid: root message, starter._
- **Mention** — an `@`-reference to the bot in a message. The bot's **only** trigger — it reacts to nothing else. _Avoid: tag, ping._
- **Answer** — a message in an owned thread that **mentions** the bot; its text, once the mention is stripped, is a human's response. A mention is what **triggers** a **turn**. _Avoid: reply (collides with Slack's thread-reply)._
- **Free discussion** — messages in an owned thread that do **not** mention the bot; people talking among themselves. They never **trigger** a turn, but they **are** part of the **transcript** the bot reads for context. _Avoid: chatter, noise._
- **Turn** — one stateless pass of the bot answering in an owned thread: it builds the **transcript**, runs the grilling model once (`claude -p`), and posts the single reply. Stateless means each turn re-reads the thread, carrying nothing between turns. _Avoid: round (a grilling-skill batch of questions), response, invocation._
- **Transcript** — the full context handed to a **turn**: the issue (title + body) followed by the **whole** owned thread, every message in order (bot and human alike, including **free discussion**), mentions stripped. Re-fetched from Slack on each turn. _Avoid: history, conversation log._
- **Nudge** — the short reply the bot gives to an empty **mention** (a message that is just its name): "mention me again with your answer." _Avoid: reminder._
- **Session registry** — the in-process map from each owned thread to its grilling state: the issue and the claude session id (`thread → (issue, session_id)`). A mention is handled only if its thread is in the registry. _Avoid: session store._
