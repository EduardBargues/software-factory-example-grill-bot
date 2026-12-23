"""Dev runner — run the REAL bot (escalation poll + Socket Mode) against a dev channel/repo.

Maps the `GRILL_DEV_*` env onto the bot's `GRILL_*` config and lowers the poll interval, then runs
the actual entry point (`grill_bot.__main__`). Label an issue in the dev repo with
`agent:grill-with-docs` and the poll opens a grilling session in the dev channel; mention the bot
in that thread to grill. Throwaway local helper — not part of a PR.

Env (.env): SLACK_BOT_TOKEN, SLACK_APP_TOKEN, GITHUB_TOKEN, GRILL_DEV_CHANNEL (where the bot posts
the opener). Optional: GRILL_DEV_REPO (owner/name to poll; defaults to this repo).
"""

import logging
import os

from dotenv import load_dotenv

import grill_bot.__main__ as bot

_DEV_POLL_SECONDS = 10
_DEFAULT_DEV_REPO = "EduardBargues/software-factory-example-grill-bot"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    load_dotenv(override=False)
    os.environ.setdefault("GRILL_DEFAULT_CHANNEL", os.environ["GRILL_DEV_CHANNEL"])
    os.environ.setdefault("GRILL_REPOS", os.environ.get("GRILL_DEV_REPO", _DEFAULT_DEV_REPO))
    os.environ.setdefault("GRILL_POLL_INTERVAL_SECONDS", str(_DEV_POLL_SECONDS))
    poll_interval = os.environ["GRILL_POLL_INTERVAL_SECONDS"]
    print(
        f"Dev bot: polling {os.environ['GRILL_REPOS']} every {poll_interval}s, "
        f"opening sessions in channel {os.environ['GRILL_DEFAULT_CHANNEL']}. Ctrl+C to stop."
    )
    bot.main()


if __name__ == "__main__":
    main()
