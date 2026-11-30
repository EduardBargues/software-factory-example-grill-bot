"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tense by role: given → future ("the issue will be…"), when → present ("the bot is mentioned…"),
then → past ("the bot delegated…"). Say each concept the same way across the three. Each adapter
is tested on its own: Slack tests mock only the `on_answer` port, never GitHub or Claude.
"""

import json
from typing import Any

from pytest_mock import MockerFixture, MockType

from grill_bot.adapters.github import IssueRef, fetch_issue
from grill_bot.adapters.slack_bot import (
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    _make_mention_handler,
    post_root,
)
from grill_bot.grilling import Issue, Message, build_transcript

OPENER_TEXT = "Session started"
BOT_USER_ID = "UBOT123"
_DEFAULT_CHANNEL = "C_TEST"


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body."""

    def __init__(self, mocker: MockerFixture) -> None:
        self._mocker = mocker
        self.say: MockType = mocker.MagicMock()
        self.client: MockType = mocker.MagicMock()
        self.on_answer: MockType = mocker.MagicMock()
        self.owned: dict[str, IssueRef] = {}
        self.posted_ts: str = ""
        self.issue: Issue = Issue(title="", body="")
        self.messages: list[Message] = []
        self.transcript: str = ""
        self.fetched_issue: Issue = Issue(title="", body="")


class _Given:
    def the_bot_will_open_a_grilling_session(
        self, scenario: Scenario, *, reporting_ts: str
    ) -> None:
        scenario.client.chat_postMessage.return_value = {"ts": reporting_ts}

    def an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str, with_issue: IssueRef
    ) -> None:
        scenario.owned[in_thread] = with_issue

    def the_issue_is(self, scenario: Scenario, *, title: str, body: str) -> None:
        scenario.issue = Issue(title=title, body=body)

    def the_thread_has(self, scenario: Scenario, messages: list[Message]) -> None:
        scenario.messages = messages

    def gh_will_return_the_issue(self, scenario: Scenario, *, title: str, body: str) -> None:
        scenario._mocker.patch("grill_bot.adapters.github.shutil.which", return_value="/bin/gh")
        completed = scenario._mocker.Mock(stdout=json.dumps({"title": title, "body": body}))
        scenario._mocker.patch("grill_bot.adapters.github.subprocess.run", return_value=completed)


class _When:
    def _handler(self, scenario: Scenario) -> Any:
        return _make_mention_handler(
            lambda thread_ts: thread_ts in scenario.owned, scenario.on_answer
        )

    def the_bot_opens_a_grilling_session(self, scenario: Scenario, *, in_channel: str) -> None:
        scenario.posted_ts = post_root(scenario.client, in_channel, OPENER_TEXT)

    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        event: dict[str, Any] = {
            "thread_ts": in_thread,
            "text": f"<@{BOT_USER_ID}> {with_answer}",
            "channel": _DEFAULT_CHANNEL,
        }
        self._handler(scenario)(event, scenario.say, scenario.client)

    def the_bot_is_mentioned_with_no_answer(self, scenario: Scenario, *, in_thread: str) -> None:
        event: dict[str, Any] = {
            "thread_ts": in_thread,
            "text": f"<@{BOT_USER_ID}>",
            "channel": _DEFAULT_CHANNEL,
        }
        self._handler(scenario)(event, scenario.say, scenario.client)

    def the_transcript_is_built(self, scenario: Scenario) -> None:
        scenario.transcript = build_transcript(scenario.issue, scenario.messages)

    def the_issue_is_fetched(self, scenario: Scenario, *, issue_ref: IssueRef) -> None:
        scenario.fetched_issue = fetch_issue(issue_ref)


class _Then:
    def the_bot_opened_a_grilling_session(
        self, scenario: Scenario, *, owning_thread: str, in_channel: str
    ) -> None:
        assert scenario.posted_ts == owning_thread
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=in_channel, text=OPENER_TEXT
        )

    def the_bot_delegated_the_answer(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.on_answer.assert_called_once_with(scenario.client, _DEFAULT_CHANNEL, in_thread)

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.say.assert_called_once_with(text=OUT_OF_SESSION_MESSAGE, thread_ts=in_thread)
        scenario.on_answer.assert_not_called()

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.say.assert_called_once_with(text=NUDGE_MESSAGE, thread_ts=in_thread)
        scenario.on_answer.assert_not_called()

    def the_transcript_included(self, scenario: Scenario, fragment: str) -> None:
        assert fragment in scenario.transcript

    def the_fetched_issue_was(self, scenario: Scenario, *, title: str, body: str) -> None:
        assert scenario.fetched_issue == Issue(title=title, body=body)


given = _Given()
when = _When()
then = _Then()
