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

from pytest_mock import MockerFixture, MockType

from grill_bot.models.claude import ClaudeSession, SessionId
from grill_bot.models.domain import GrillingSession
from grill_bot.models.github import IssueRef
from grill_bot.models.slack import ChannelId, Mention, MessageTs, SlackThread, ThreadTs
from grill_bot.use_cases.on_bot_mentioned import (
    DONE_REACTION,
    FAILED_REACTION,
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    TURN_FAILED_MESSAGE,
    WORKING_REACTION,
    on_bot_mentioned,
)
from grill_bot.use_cases.poll_for_escalations import GRILL_LABEL, find_escalations

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
MESSAGE_TS = "msg.001"  # the human's @mention message (what the bot reacts to)
SESSION_ID = "sess-test-abc"
GITHUB_TOKEN = "ghp-test"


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
        self.claude_run.return_value = mocker.MagicMock(
            stdout=json.dumps({"result": "", "session_id": SESSION_ID})
        )
        # GitHub: the adapter constructs a PyGithub client — mock the class; the adapter runs.
        self.github: MockType = mocker.patch("grill_bot.adapters.github.Github")
        self.github.return_value.get_repo.return_value.get_issues.return_value = []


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
            )
        )

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.claude_run.return_value.stdout = json.dumps(
            {"result": reply, "session_id": SESSION_ID}
        )

    def claude_will_fail(self, scenario: Scenario) -> None:
        scenario.claude_run.side_effect = subprocess.CalledProcessError(1, "claude")

    def issues_await_grilling(self, scenario: Scenario, *, by_repo: dict[str, list[int]]) -> None:
        def _get_repo(name: str) -> _FakeRepo:
            return _FakeRepo(
                issues=[
                    _FakeIssue(number=number, labels=[_FakeLabel(GRILL_LABEL)])
                    for number in by_repo.get(name, [])
                ]
            )

        scenario.github.return_value.get_repo.side_effect = _get_repo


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
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=WORKING_REACTION
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=DONE_REACTION
        )

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=TURN_FAILED_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_run.assert_called_once()
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=WORKING_REACTION
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=FAILED_REACTION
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


given = _Given()
when = _When()
then = _Then()
