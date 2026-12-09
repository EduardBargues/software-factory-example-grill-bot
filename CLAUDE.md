# software-factory-example-grill-bot

Slack grilling bot for the software factory: convenes a needs-a-human ticket in a Slack thread, then runs grill -> to-spec -> to-tickets back into the factory (home-repo ADR-0005). Part of a multi-repo **software factory** (home-repo ADR-0001).

Read before proposing changes, and use their terms exactly:

- [`GLOSSARY.md`](GLOSSARY.md) — this repo's vocabulary (shared factory terms live in the hub).
- [`CODING_STANDARDS.md`](CODING_STANDARDS.md) — fuzzy rules the review brake enforces.
- [`docs/adr/`](docs/adr/) — Architecture Decision Records.

## The multi-repo factory

- **Hub** — [`software-factory-example-home-repo`](https://github.com/EduardBargues/software-factory-example-home-repo) (`../software-factory-example-home-repo`; clone if missing). **Read its `CLAUDE.md` to understand — or answer questions about — the whole factory** (brakes, accelerators, topology). Run *cross-repo* sessions from there.

## Run the factory locally

This repo's factory **explore** task can run on your Mac (sandcastle in a Seatbelt sandbox, coexisting with cloud CI). One command sets it up and starts it: **`./.sandcastle/start.sh`**. See the hub's [`sandcastle/README.md`](https://github.com/EduardBargues/software-factory-example-home-repo/blob/main/sandcastle/README.md) (the runner is hub-owned and pulled at `@v0`; ADR-0010). *(For the Python contributor toolchain instead, run `./scripts/dev-setup.sh`.)*

## Agent skills

### Issue tracker

Issues and specs are tracked in this repo's **GitHub Issues** (via the `gh` CLI). See `docs/agents/issue-tracker.md`.
