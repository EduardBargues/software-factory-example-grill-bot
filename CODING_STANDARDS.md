# Coding standards

Conventions the factory enforces — some as automated **checks**, the rest by the **review**
brake (for what no check can express). Grown and pruned via `/retro`.

## Architecture — ports & adapters

- **One technology per adapter.** Each vendor (Slack, GitHub, Claude, AWS, …) lives in its own `src/grill_bot/adapters/<tech>.py`; an adapter speaks only its own technology. *(Adapter independence + inward-pointing imports are checked by import-linter — see `[tool.importlinter]`; review need not re-verify those.)*
- **Adapters are pure functions over primitives.** They take a client/token plus plain values and return plain values — no injected callables or ports, no held state, no side effect beyond the one vendor call.
- **The domain orchestrates; the entry point wires.** Cross-adapter logic lives in a use-case (`use_case_*.py`) that calls the adapters; `__main__.py` owns the I/O wiring (the Socket Mode connection, composition). The domain reaches a vendor only *through* an adapter, never a vendor SDK directly for behaviour.
- **Prefer a maintained library over a CLI subprocess** for a third-party service — unless a reason is recorded in the adapter (e.g. `adapters/claude.py` keeps `claude -p` for subscription auth).

A structural violation of the above is a **blocking** review finding, not a deferrable nicety: surface it in the verdict so a human restructures before merge.

## Testing

- **Tests are domain scenarios.** Assert what the bot *does* — mock the adapters (the I/O boundary) and check the behaviour. Never assert adapter mechanics, and never test an internal helper in isolation (the scenario that exercises it covers it).
- **The DSL speaks the domain** — the `given`/`when`/`then` helpers in [`tests/dsl.py`](tests/dsl.py) read in [`GLOSSARY.md`](GLOSSARY.md) vocabulary, conjugated by role: **given** future ("the bot *will* open…"), **when** present ("the bot *opens*…"), **then** past ("the bot *opened*…"). Say the same concept the same way across the three. *(Mechanical rules — `test_when_` naming, given/when/then usage, assert-only-via-`then`, pytest-mock — are enforced by `scripts/check_test_conventions.py` + ruff.)*
- **One verb per co-occurring set.** When conditions always hold together — an active session always has an issue and a thread — put them under a single `given`; don't split what can't occur apart.
