# `.sandcastle/` — local factory runner

Wayfinder **T1** (map #49). Runs the factory's **explore** task on the developer's machine
via [`@ai-hero/sandcastle`](https://github.com/mattpocock/sandcastle)'s native macOS
**Seatbelt** sandbox — **coexisting** with the cloud runner, not replacing it.

This directory is **tracked** so anyone can run the local factory. Only your credential and
install/runtime artifacts stay out of git — see [`.gitignore`](.gitignore) (`.env`,
`node_modules/`, `logs/`, `worktrees/`).

## Setup (once)

```bash
cd .sandcastle
npm install                 # installs @ai-hero/sandcastle (pinned in package-lock.json)
cp .env.example .env        # then put your sandbox credential in .env (see Auth below)
```

## Run it

```bash
node run-explore.mjs <issue-number>                    # DRY RUN: prints the verdict, posts nothing
node run-explore.mjs <issue-number> --post             # also comments AND applies sf:local + verdict:* labels
node run-explore.mjs <issue-number> --repo owner/name  # cross-repo
```

- Default is a **dry run** so a human reviews the AI verdict before it posts.
- `--post` comments the verdict and applies the owner/provenance label `sf:local` plus the
  matching `verdict:*` label (swap-don't-stack). It **never** applies `agent:implement` —
  that would trip the live cloud implementer (coexistence, wayfinder T3 #51).

## Auth — a token in the environment, not your Keychain

The Seatbelt sandbox gets a fresh `$HOME` and **cannot reach the host macOS Keychain**, so
your interactive `claude` subscription login does **not** carry into the sandbox. Provide a
token via the environment instead (sandcastle's documented path), exactly one of:

- **`CLAUDE_CODE_OAUTH_TOKEN`** — uses your Claude **subscription**; generate with `claude setup-token`.
- **`ANTHROPIC_API_KEY`** — API billing.

Put it in `.sandcastle/.env` (gitignored; `chmod 600`) or export it in your shell. Source it
from your secret manager — **never hardcode or commit it**.

## ⚠️ Dependency note (supply-chain)

The package is **`@ai-hero/sandcastle`** (Matt Pocock's "AI Hero" org;
repo `github.com/mattpocock/sandcastle`; `npm audit` → 0 vulnerabilities).

Do **not** install the bare name **`sandcastle`** — that is an unrelated, abandoned 2013
package that pulls `lodash@2.4.2` and carries a **critical command-injection + prototype-
pollution** advisory. Name collision; verify the scope.

## Faithful to the cloud explore task

Mirrors `.github/workflows/agent-explore.yml` exactly: model `claude-haiku-4-5-20251001`,
`--permission-mode plan`, allowed `Read Grep Glob`, disallowed
`Bash Edit Write WebFetch WebSearch NotebookEdit`, input `.factory/ticket.md`
(`# Ticket #<n>` / `## Title` / `## Body`), output posted as an issue comment plus
`sf:local` + `verdict:*` labels.
Isolation: a fresh named-branch git worktree, never the live working dir.
