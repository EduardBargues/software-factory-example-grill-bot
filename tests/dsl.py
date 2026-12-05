"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tests describe domain scenarios — what the bot does — not adapter mechanics or internal helpers.
We mock only the EXTERNAL DEPENDENCIES our code calls (the Slack `WebClient`, the claude CLI
subprocess, the PyGithub client); the adapters themselves run for real, so they are covered
*indirectly* by these scenarios. Never mock our own adapter functions, and never write a dedicated
adapter test. Tense by role: given → future, when → present, then → past.
"""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pytest_mock import MockerFixture, MockType

from grill_bot.config import GrillConfig
from grill_bot.models.claude import ClaudeSession, SessionId
from grill_bot.models.domain import GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueRef, Label
from grill_bot.models.slack import ChannelId, Mention, MessageTs, Reaction, SlackThread, ThreadTs
from grill_bot.use_cases.on_bot_mentioned import (
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    TURN_FAILED_MESSAGE,
    on_bot_mentioned,
)
from grill_bot.use_cases.open_grilling_session import open_grilling_session
from grill_bot.use_cases.poll_for_escalations import find_escalations

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
MESSAGE_TS = "msg.001"  # the human's @mention message (what the bot reacts to)
SESSION_ID = "sess-test-abc"
GITHUB_TOKEN = "ghp-test"
OPENER_TS = "opener.ts.001"  # ts of the opener header the bot posts to start a session
_WORKDIR = Path("/tmp/grill-test")  # turn-test sessions never touch the fs via workdir
HUB_URL = CloneUrl("https://github.com/owner/hub.git")  # mocked; the fake clone lays down skills


@dataclass(frozen=True)
class _FakeLabel:
    name: str


@dataclass(frozen=True)
class _FakeIssue:
    number: int
    labels: list[_FakeLabel]


@dataclass(frozen=True)
class _FakeRepo:
    issues: list[_FakeIssue]

    def get_issues(self, **_kwargs: object) -> list[_FakeIssue]:
        return self.issues


def _fake_git_clone(cmd: list[str], **_kwargs: object) -> None:
    """Stands in for `git clone`: lays down a minimal tree so copy_tree has real files to copy."""
    into = Path(cmd[-1])
    if into.name == "hub":
        skills = into / ".claude" / "skills" / "grilling"
        skills.mkdir(parents=True)
        (skills / "SKILL.md").write_text("# grilling")
    else:
        into.mkdir(parents=True, exist_ok=True)


def _stream_json(reply: str) -> str:
    """Fake `claude -p --output-format stream-json` stdout: init, one assistant block, result."""
    return "\n".join(
        [
            json.dumps({"type": "system", "subtype": "init", "session_id": SESSION_ID}),
            json.dumps(
                {"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}}
            ),
            json.dumps(
                {"type": "result", "subtype": "success", "session_id": SESSION_ID, "result": reply}
            ),
        ]
    )


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body.

    Mocks the external dependencies — never our adapters:
      - `client`     : the Slack `WebClient` the slack adapter calls.
      - `claude_run` : the subprocess the claude adapter shells out to.
      - `github`     : the PyGithub client the github adapter constructs.
    """

    def __init__(self, mocker: MockerFixture) -> None:
        self.client: MockType = mocker.MagicMock()
        self.sessions: list[GrillingSession] = []
        self.detected: list[IssueRef] = []
        # Claude: shelled out via subprocess — mock the subprocess; the adapter parses its stdout.
        mocker.patch("grill_bot.adapters.claude.shutil.which", return_value="/usr/bin/claude")
        self.claude_run: MockType = mocker.patch("grill_bot.adapters.claude.subprocess.run")
        self.claude_run.return_value = mocker.MagicMock(stdout=_stream_json(""))
        # GitHub: the adapter constructs a PyGithub client — mock the class; the adapter runs.
        self.github: MockType = mocker.patch("grill_bot.adapters.github.Github")
        self.github.return_value.get_repo.return_value.get_issues.return_value = []
        # The single issue the opener fetches and relabels (configured by `an_escalation_to_open`).
        self.grilled_issue: MockType = mocker.MagicMock()
        self.github.return_value.get_repo.return_value.get_issue.return_value = self.grilled_issue
        # post_message returns the posted message's ts; the opener uses the first as the thread id.
        self.client.chat_postMessage.return_value = {"ts": OPENER_TS}
        # Git: the adapter shells out to `git` — mock the subprocess; the fake lays down files.
        self.git_run: MockType = mocker.patch("grill_bot.adapters.git.run")
        self.git_run.side_effect = _fake_git_clone


class _Given:
    def an_active_grilling_session(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        issue: IssueRef,
        session_id: str = SESSION_ID,
    ) -> None:
        scenario.sessions.append(
            GrillingSession(
                slack_thread=SlackThread(channel=ChannelId(CHANNEL), thread_ts=ThreadTs(in_thread)),
                issue=issue,
                claude_session=ClaudeSession(id=SessionId(session_id)),
                workdir=_WORKDIR / in_thread,
            )
        )

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.claude_run.return_value.stdout = _stream_json(reply)

    def claude_will_fail(self, scenario: Scenario) -> None:
        scenario.claude_run.side_effect = subprocess.CalledProcessError(1, "claude")

    def issues_await_grilling(self, scenario: Scenario, *, by_repo: dict[str, list[int]]) -> None:
        def _get_repo(name: str) -> _FakeRepo:
            return _FakeRepo(
                issues=[
                    _FakeIssue(number=number, labels=[_FakeLabel(Label.GRILL)])
                    for number in by_repo.get(name, [])
                ]
            )

        scenario.github.return_value.get_repo.side_effect = _get_repo

    def an_escalation_to_open(self, scenario: Scenario, *, titled: str, body: str) -> None:
        scenario.grilled_issue.title = titled
        scenario.grilled_issue.body = body


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        suffix = f" {with_answer}" if with_answer else ""
        mention = Mention(
            channel=ChannelId(CHANNEL),
            thread_ts=ThreadTs(in_thread),
            message_ts=MessageTs(MESSAGE_TS),
            text=f"<@{BOT_USER_ID}>{suffix}",
        )
        on_bot_mentioned(scenario.client, scenario.sessions, mention)

    def the_repos_are_polled(self, scenario: Scenario, *, repos: list[str]) -> None:
        scenario.detected = find_escalations(GITHUB_TOKEN, repos)

    def the_escalation_is_opened(
        self, scenario: Scenario, *, issue: IssueRef, default_channel: str, workdir_base: Path
    ) -> None:
        config = GrillConfig(
            default_channel=ChannelId(default_channel), workdir_base=workdir_base, hub_url=HUB_URL
        )
        open_grilling_session(scenario.client, GITHUB_TOKEN, scenario.sessions, issue, config)


class _Then:
    def the_bot_answered(
        self,
        scenario: Scenario,
        reply: str,
        *,
        in_thread: str,
        with_session_id: str,
        with_answer: str,
    ) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=reply, thread_ts=in_thread
        )
        scenario.claude_run.assert_called_once()
        command = scenario.claude_run.call_args.args[0]
        assert "--resume" in command
        assert with_session_id in command
        assert scenario.claude_run.call_args.kwargs["input"] == with_answer
        assert "--allowedTools" in command
        assert "Edit" not in command
        assert scenario.claude_run.call_args.kwargs["cwd"] == _WORKDIR / in_thread
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.DONE
        )

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=TURN_FAILED_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_run.assert_called_once()
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.FAILED
        )

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=OUT_OF_SESSION_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_run.assert_not_called()

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=NUDGE_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_run.assert_not_called()

    def the_escalations_detected_were(
        self, scenario: Scenario, *, expected: list[IssueRef]
    ) -> None:
        assert scenario.detected == expected

    def the_grilling_session_was_opened(
        self, scenario: Scenario, *, in_channel: str, opening_with: str, for_issue: IssueRef
    ) -> None:
        posts = scenario.client.chat_postMessage.call_args_list
        assert posts[0].kwargs["channel"] == in_channel
        assert posts[0].kwargs["thread_ts"] is None
        assert posts[1].kwargs["channel"] == in_channel
        assert posts[1].kwargs["text"] == opening_with
        assert posts[1].kwargs["thread_ts"] == OPENER_TS
        assert len(scenario.sessions) == 1
        opened = scenario.sessions[0]
        assert opened.issue == for_issue
        assert opened.slack_thread.channel == in_channel
        meta = json.loads((opened.workdir / "session.json").read_text())
        assert meta["issue"]["number"] == for_issue.number
        assert meta["claude_session"]["id"] == SESSION_ID
        assert meta["slack_thread"]["thread_ts"] == OPENER_TS
        assert (opened.workdir / ".claude" / "skills" / "grilling").exists()
        assert not (opened.workdir / "hub").exists()  # hub clone deleted after skills copied
        assert (opened.workdir / "repo").exists()
        start_cmd = scenario.claude_run.call_args.args[0]
        assert "--allowedTools" in start_cmd
        assert "Edit" not in start_cmd
        assert scenario.claude_run.call_args.kwargs["cwd"] == opened.workdir
        assert "/grilling" in scenario.claude_run.call_args.kwargs["input"]
        scenario.grilled_issue.remove_from_labels.assert_called_once_with(Label.GRILL)
        scenario.grilled_issue.add_to_labels.assert_called_once_with(Label.ACTIVE)


given = _Given()
when = _When()
then = _Then()
