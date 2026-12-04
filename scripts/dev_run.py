"""Dev runner — open ONE grilling session (bot speaks first) and listen, to test turns locally.

Stands in for the not-yet-built polling loop (#7): it fetches the issue, STARTS a Claude session
seeded with it, posts a header + the opening questions, registers the GrillingSession, and starts
the bot. Mention @grill-bot in the opened thread and it RESUMES that session (fast — no
re-exploration). Throwaway local helper — not part of the PR.

Env (.env): SLACK_BOT_TOKEN, SLACK_APP_TOKEN, GITHUB_TOKEN, GRILL_DEV_CHANNEL (channel id/name the
bot was invited to). Optional: GRILL_DEV_REPO (owner/name), GRILL_DEV_ISSUE (number).
"""

import os
from typing import Any

from dotenv import load_dotenv
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler

from grill_bot.adapters import claude, github, slack
from grill_bot.models.claude import ClaudeSession
from grill_bot.models.domain import GrillingSession
from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from grill_bot.models.slack import ChannelId, Mention, MessageTs, SlackThread, ThreadTs
from grill_bot.use_cases.on_bot_mentioned import on_bot_mentioned


def main() -> None:
    load_dotenv(override=False)
    bot_token = os.environ["SLACK_BOT_TOKEN"]
    app_token = os.environ["SLACK_APP_TOKEN"]
    github_token = os.environ["GITHUB_TOKEN"]
    channel = os.environ["GRILL_DEV_CHANNEL"]
    repo = os.environ.get("GRILL_DEV_REPO", "EduardBargues/software-factory-example-grill-bot")
    number = int(os.environ.get("GRILL_DEV_ISSUE", "6"))

    app = App(token=bot_token)
    issue_ref = IssueRef(repo=RepoName(repo), number=IssueNumber(number))
    details = github.fetch_issue(github_token, issue_ref.repo, issue_ref.number)

    # Initiate the thread first (issue linked), THEN start the session and grill — so the thread
    # opens right away and the first questions follow once the turn is ready (#7's flow for real).
    issue_url = f"https://github.com/{repo}/issues/{number}"
    dev_channel = ChannelId(channel)
    thread_ts = ThreadTs(
        slack.post_message(
            app.client,
            dev_channel,
            f"Grilling <{issue_url}|{repo}#{number}>: {details.title} — mention me here.",
        )
    )
    context = (
        f"You are grilling issue {repo}#{number} to sharpen it into a spec. "
        f"Open with your first round of questions.\n\n# {details.title}\n\n{details.body}"
    )
    session_id, first_reply = claude.start_session(context)
    slack.post_message(app.client, dev_channel, first_reply, thread_ts)
    sessions = [
        GrillingSession(
            slack_thread=SlackThread(channel=dev_channel, thread_ts=thread_ts),
            issue=issue_ref,
            claude_session=ClaudeSession(id=session_id),
        )
    ]
    print(f"Opened a session in {channel} (thread {thread_ts}) for {repo}#{number}.")
    print("Mention the bot in that thread to continue the grilling.")

    @app.event("app_mention")
    def handle_mention(event: dict[str, Any]) -> None:
        raw_thread_ts = event.get("thread_ts")
        mention = Mention(
            channel=ChannelId(str(event.get("channel") or "")),
            thread_ts=ThreadTs(str(raw_thread_ts)) if raw_thread_ts else None,
            message_ts=MessageTs(str(event.get("ts") or "")),
            text=str(event.get("text") or ""),
        )
        on_bot_mentioned(app.client, sessions, mention)

    SocketModeHandler(app, app_token).start()  # type: ignore[no-untyped-call]


if __name__ == "__main__":
    main()
