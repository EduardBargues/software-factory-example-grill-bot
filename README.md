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

## Configuration

| Variable | Required | Default | Description |
|---|---|---|---|
| `SLACK_BOT_TOKEN` | yes | — | Slack bot token (`xoxb-…`). |
| `SLACK_APP_TOKEN` | yes | — | Slack app-level token (`xapp-…`) for Socket Mode. |
| `GITHUB_TOKEN` | yes | — | GitHub token with repo read access. |
| `GRILL_DEFAULT_CHANNEL` | yes | — | Slack channel ID where new grilling sessions are opened. |
| `GRILL_REPOS` | no | `EduardBargues/software-factory-example-grill-bot` | Comma-separated list of `owner/repo` repos to poll for escalations. |
| `GRILL_WORKDIR` | no | `~/.grill-bot/sessions` | Base directory for per-session working trees. |
| `GRILL_HUB_REPO` | no | `EduardBargues/software-factory-example-home-repo` | Hub repo whose `.claude/skills` are cloned per grilling session. |
| `GRILL_POLL_INTERVAL_SECONDS` | no | `60` | How often (in seconds) the bot polls repos for escalations. Must be a positive whole number. |

## Brakes

`ruff`, `mypy --strict`, `pytest` (+coverage), plus `gitleaks` / `bandit` /
`pip-audit` / `actionlint`, run via pre-commit and the `brakes` CI check.
