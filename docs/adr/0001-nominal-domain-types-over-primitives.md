---
status: proposed
---

# Nominal domain types over bare primitives, with a tech-coupled domain

## Context

The bot is already maximally *statically* typed: mypy `strict` plus `disallow_any_*`,
gating every commit; `Any` is quarantined to the `__main__` I/O boundary. So "strengthen
typing to ease agentic development" has no headroom in *more mypy strictness* — the leverage
left is in **shrinking the space of mistakes an agent can make silently**.

Two gaps remained. (1) The domain passes bare `str`/`int` for distinct concepts —
`thread_ts`, `message_ts`, `channel`, `session_id` are all `str`, so an agent can swap two of
them and the type checker stays silent; `repo` ("owner/name") and issue `number` have
invariants nothing enforces. (2) External data (Slack events, GitHub, the Claude CLI, env
vars) is extracted at the boundary but never validated — the types describe what *should*
arrive, nothing enforces it at runtime.

## Decision

**1. No naked primitives for domain concepts.** Replace bare `str`/`int`/`bool` with nominal
types, chosen by whether the concept carries a checkable invariant:

- **Validating value object** (frozen dataclass, checks in `__post_init__`) when there is an
  invariant to prove: `RepoName` ("owner/name"), `IssueNumber` (positive).
- **`NewType`** when the concept is an opaque token with no checkable structure but a real
  swap risk: `ChannelId`, `ThreadTs`, `MessageTs`, `SessionId`.
- **Tagged union** for a closed set of variants that carry different fields: `Author = Bot |
  Human(UserId)` replaces `is_bot: bool`. The bot has no name by construction (so "a bot named
  Alice" is unrepresentable); a `Human` carries the Slack `UserId` of a real person. The
  transcript matches exhaustively on it, so it can always tell its own prior questions from
  human input. (Display-name resolution is deferred — `Human` carries the opaque `UserId` for
  now.)

**2. Parse, don't validate — one funnel per type.** Every wrapper is built through a single
parse step that validates and then brands; even opaque tokens get at least a non-empty guard
(today `__main__` can produce `""` via `str(event.get(...) or "")`). Holding the type is
therefore proof the check ran. A failed parse raises a domain `InvalidInput`, caught at the
entry/use-case layer and surfaced as a Slack error reaction/reply — the Socket Mode listener
never dies on one malformed event.

**3. Models move to a `models/` package, grouped by the language they speak:**

```
grill_bot/
  models/
    slack.py    # SlackThread, Mention, Message, Author + ChannelId/ThreadTs/MessageTs/UserId  (leaf)
    github.py   # GithubIssueRef, GithubIssue + RepoName/IssueNumber         (leaf)
    claude.py   # ClaudeSession + SessionId                                   (leaf)
    domain.py   # GrillingSession, ... composed of the adapter-language models
  adapters/     # one tech each; speak only their own models/<tech>
  use_cases/    # entry points (on_bot_mentioned, poll_for_escalations); bridge the two
```

**4. The domain is tech-coupled by composition, not insulated.** `GrillingSession` *is* a
Slack thread + a GitHub issue + a Claude session, so `models/domain.py` **imports** the
adapter-language models and composes them (`GrillingSession` holds a `SlackThread`, a
`GithubIssueRef`, a `ClaudeSession`). The adapter-language models are the dependency leaves;
`domain` sits above them. Entities compose **locators** (`GithubIssueRef`, `SlackThread`), not
full content, when they only need to *find* a thing.

**5. Dependency rules (to become import-linter contracts):**

- `models/{slack,github,claude}` import nothing internal; mutually independent.
- `models/domain` imports only `models/{slack,github,claude}`.
- Each adapter imports only its own `models/<tech>`; adapters are mutually independent and
  never import `domain` or `use_cases`.
- `use_cases/*` import `models/domain` and the adapters they call; are mutually independent;
  nobody imports `use_cases` except the process entry (`__main__`).

The **use case is the bridge**: it reads `session.slack_thread` and hands that `SlackThread`
to `slack.post_message(...)`.

## Considered options

- **Keep the domain a pure tech-neutral leaf** (parallel `*Id` types, adapters map to/from
  them). Rejected: this bot is inherently Slack + GitHub + Claude, not a swappable-backend
  product, so the insulation never pays off and the parallel types are pure ceremony.
- **`NewType` everywhere** (closest analog to TypeScript branded types, zero cost). Rejected
  as the sole mechanism: a `NewType` constructor is a no-op, so it cannot validate — it does
  nothing for the runtime-validation goal where an invariant exists.
- **Adopt pydantic** for boundary validation. Deferred: the two JSON envelopes (Slack event,
  Claude CLI) are 4 and 2 fields; hand-rolled parses over frozen dataclasses cover them with
  zero new dependencies, which also fits the supply-chain posture. Revisit only if envelopes
  grow into deep nested schemas.

## Consequences

- **`CODING_STANDARDS.md` must change.** "Adapters are pure functions over primitives… return
  plain values" no longer holds — adapters now speak typed models. (The other standard,
  "model a real-world link as one cohesive type", this decision *fulfils*.)
- The domain names Slack/GitHub/Claude vocabulary; swapping a vendor (e.g. Slack → Discord)
  now ripples into `models/domain.py`. Accepted deliberately per the trade-off above.
- import-linter contracts are rewritten for the `models/`-and-`use_cases/` layout; this also
  removes the current smell where `use_case_poll_for_escalations` imports `IssueRef` *from*
  `use_case_on_bot_mentioned`.
- Tests and the DSL construct these types instead of raw strings; the DSL stays in GLOSSARY
  vocabulary.
