# Coding standards

Conventions the factory enforces — some as automated **checks**, the rest by the **review**
brake (for what no check can express). Grown and pruned via `/retro`.

## Architecture — ports & adapters

- **One technology per adapter.** Each vendor (Slack, GitHub, Claude, AWS, …) lives in its own `src/grill_bot/adapters/<tech>.py`; an adapter speaks only its own technology. *(Adapter independence + inward-pointing imports are checked by import-linter — see `[tool.importlinter]`; review need not re-verify those.)*
- **Adapters are pure functions over typed models.** They take a client/token plus values typed in their own `models/<tech>` language and return those typed models — no injected callables or ports, no held state, no side effect beyond the one vendor call. An adapter parses raw vendor data into its typed models at the boundary; raw primitives never leave it. *(Adapters speak only their own `models/<tech>`; the use case bridges domain ↔ adapter — see ADR-0001.)*
- **Models live in `models/`, grouped by the language they speak** (`models/{slack,github,claude}.py` are tech leaves; `models/domain.py` composes them). Domain concepts use nominal types, not bare `str`/`int`/`bool`; raw values are parsed into them once, at the boundary. Direction and leaf-ness are checked by import-linter — see ADR-0001.
- **The domain orchestrates; the entry point wires.** Cross-adapter logic lives in a use-case (`use_case_*.py`) that calls the adapters; `__main__.py` owns the I/O wiring (the Socket Mode connection, composition). The domain reaches a vendor only *through* an adapter, never a vendor SDK directly for behaviour.
- **`config.py` parses the environment; `__main__.py` passes it through.** An env value that can be invalid is parsed in `config.py` into a nominal type from `models/`. `__main__.py` reads `os.environ` and hands the value to `config.py`, with no validation of its own.
- **Prefer a maintained library over a CLI subprocess** for a third-party service — unless a reason is recorded in the adapter (e.g. `adapters/claude.py` keeps `claude -p` for subscription auth).

A structural violation of the above is a **blocking** review finding, not a deferrable nicety: surface it in the verdict so a human restructures before merge.

## Domain modeling

- **Code vocabulary matches [`GLOSSARY.md`](GLOSSARY.md).** One name per concept — no synonyms (don't call a grilling session "owned" in code while the glossary calls it a grilling session). Coin or rename a term in both places together.
- **Model a real-world link as one cohesive type.** A thing that joins several systems — a grilling session spanning a Slack thread, a GitHub issue, and a Claude session — is one dataclass holding all its parts, not a dict keyed by one part with the rest scattered.

## Testing

- **Tests are domain scenarios.** Assert what the bot *does*, and never test an internal helper in isolation (the scenario that exercises it covers it).
- **A scenario drives the bot from the outside** and checks what the outside world can see: what it sent out (vendor calls, Slack messages, stdout, logs, exit code) and what it stored.
- **Beyond that, write tests however you like** — any name, plain `assert`s, helpers or none. Review never asks for a format. Older tests use the given/when/then helpers in [`tests/dsl.py`](tests/dsl.py) and stay as they are. *(Tests import only public names from the package: enforced by the hub's `check-test-conventions` Shared check.)*
- **Fake the technology, not our own code** — *a hard factory rule.* Fake only the **external dependencies** our code calls — the Slack `WebClient`, the GitHub SDK (PyGithub), the `claude` subprocess — **never our own adapter functions**. The adapters then run for real and are covered **indirectly** by the scenarios; there are **no dedicated adapter tests**. Faking an adapter function (e.g. `mocker.patch("…adapters.slack.post_message")`) hides its bugs and leaves it uncovered — the exact mistake this rule exists to prevent. Coverage omits only `__main__` (the composition root: thread + Socket Mode + env wiring, no business logic); adapters are never omitted. Env parsing in `config.py` is covered by a scenario that sets the env value, like any other behaviour. **A fake behaves like the real dependency**: it answers from what it is asked and fails on a request it doesn't know. Take what it returns, raises or writes from a recorded response or the dependency's docs or types; a fake that drifts from them passes against behaviour that doesn't exist.
