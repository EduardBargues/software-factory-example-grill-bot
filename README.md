# software-factory-example-grill-bot

Slack grilling bot for the software factory: convenes a needs-a-human ticket in a Slack thread, then runs grill -> to-spec -> to-tickets back into the factory (home-repo ADR-0005).

Part of a multi-repo software factory — see the hub:
<https://github.com/EduardBargues/software-factory-example-home-repo>.

## Run the factory locally

Run this repo's factory **explore** task on your Mac (sandcastle in a Seatbelt sandbox,
coexisting with cloud CI) with one command — it sets up tools + credential and starts the poller:

```bash
./.sandcastle/start.sh
```

See the hub's [`sandcastle/README.md`](https://github.com/EduardBargues/software-factory-example-home-repo/blob/main/sandcastle/README.md) for details — the runner engine and docs are hub-owned and pulled at `@v0` (ADR-0010).

## Dev setup (to contribute code)

```bash
./scripts/dev-setup.sh
```

Installs the Python toolchain (uv, Python 3.12) and the pre-commit hook that runs the brakes.
Re-run it after the hub's `v0` tag moves: pre-commit keeps its cached copy, so a hook added to the
hub since then is reported as not present and the commit fails.

## Brakes

`ruff`, `mypy --strict`, `pytest` (+coverage), plus `gitleaks` / `bandit` /
`pip-audit` / `actionlint`, run via pre-commit and the `brakes` CI check.
