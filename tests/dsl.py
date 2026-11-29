"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tense by role: given → future ("the bot will open…"), when → present ("the bot opens…"),
then → past ("the bot opened…"). Say each concept the same way across the three.
"""

from typing import Any

from pytest_mock import MockerFixture, MockType

from grill_bot.adapters.slack_bot import (
    EMPTY_MENTION_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    IssueRef,
    _do_turn,
    _make_mention_handler,
    post_root,
)

OPENER_TEXT = "Session started"
BOT_USER_ID = "UBOT123"
_DEFAULT_CHANNEL = "C_TEST"


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body."""

    def __init__(self, mocker: MockerFixture) -> None:
        self._mocker = mocker
        self.say: MockType = mocker.MagicMock()
        self.client: MockType = mocker.MagicMock()
        self.executor: MockType = mocker.MagicMock()
        self.owned: dict[str, IssueRef] = {}
        self.posted_ts: str = ""


class _Given:
    def the_bot_will_open_a_grilling_session(
        self, scenario: Scenario, *, reporting_ts: str
    ) -> None:
        scenario.client.chat_postMessage.return_value = {"ts": reporting_ts}

    def an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str, with_issue: IssueRef
    ) -> None:
        scenario.owned[in_thread] = with_issue

    def the_issue_body_is(self, scenario: Scenario, body: str) -> None:
        scenario._mocker.patch("grill_bot.adapters.slack_bot._fetch_issue_body", return_value=body)

    def the_transcript_is(self, scenario: Scenario, messages: list[dict[str, Any]]) -> None:
        scenario.client.conversations_replies.return_value = {"messages": messages}

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario._mocker.patch("grill_bot.adapters.slack_bot.run_turn", return_value=reply)


class _When:
    def _handler(self, scenario: Scenario) -> Any:
        return _make_mention_handler(
            scenario.owned,
            scenario.client,
            BOT_USER_ID,
            scenario.executor,
        )

    def the_bot_opens_a_grilling_session(self, scenario: Scenario, *, in_channel: str) -> None:
        scenario.posted_ts = post_root(scenario.client, in_channel, OPENER_TEXT)

    def the_bot_is_mentioned(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        with_answer: str,
        event_id: str = "EVT001",
    ) -> None:
        event: dict[str, Any] = {
            "thread_ts": in_thread,
            "text": f"<@{BOT_USER_ID}> {with_answer}",
            "event_id": event_id,
            "channel": _DEFAULT_CHANNEL,
        }
        self._handler(scenario)(event, scenario.say)

    def the_bot_is_mentioned_with_no_answer(self, scenario: Scenario, *, in_thread: str) -> None:
        event: dict[str, Any] = {
            "thread_ts": in_thread,
            "text": f"<@{BOT_USER_ID}>",
            "event_id": "EVT_EMPTY",
            "channel": _DEFAULT_CHANNEL,
        }
        self._handler(scenario)(event, scenario.say)

    def the_bot_receives_the_same_event_twice(self, scenario: Scenario, *, in_thread: str) -> None:
        handler = self._handler(scenario)
        event: dict[str, Any] = {
            "thread_ts": in_thread,
            "text": f"<@{BOT_USER_ID}> yes",
            "event_id": "DUPE001",
            "channel": _DEFAULT_CHANNEL,
        }
        handler(event, scenario.say)
        handler(event, scenario.say)

    def the_bot_is_mentioned_twice_in_quick_succession(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        handler = self._handler(scenario)
        for idx in range(2):
            event: dict[str, Any] = {
                "thread_ts": in_thread,
                "text": f"<@{BOT_USER_ID}> answer {idx}",
                "event_id": f"EVT_{idx}",
                "channel": _DEFAULT_CHANNEL,
            }
            handler(event, scenario.say)

    def the_bot_runs_a_turn(self, scenario: Scenario, *, in_thread: str, in_channel: str) -> None:
        issue_ref = scenario.owned[in_thread]
        _do_turn(scenario.client, in_channel, in_thread, issue_ref, BOT_USER_ID)


class _Then:
    def the_bot_opened_a_grilling_session(
        self, scenario: Scenario, *, owning_thread: str, in_channel: str
    ) -> None:
        assert scenario.posted_ts == owning_thread
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=in_channel, text=OPENER_TEXT
        )

    def the_bot_responded_with(self, scenario: Scenario, answer: str, *, in_thread: str) -> None:
        scenario.say.assert_called_once_with(text=answer, thread_ts=in_thread)

    def the_bot_said_it_was_out_of_session(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.say.assert_called_once_with(text=OUT_OF_SESSION_MESSAGE, thread_ts=in_thread)

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.say.assert_called_once_with(text=EMPTY_MENTION_MESSAGE, thread_ts=in_thread)

    def the_bot_submitted_a_turn(self, scenario: Scenario) -> None:
        scenario.executor.submit.assert_called_once()

    def the_bot_submitted_only_one_turn(self, scenario: Scenario) -> None:
        scenario.executor.submit.assert_called_once()

    def the_bot_posted_the_claude_reply(
        self, scenario: Scenario, reply: str, *, in_thread: str, in_channel: str
    ) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=in_channel, text=reply, thread_ts=in_thread
        )


given = _Given()
when = _When()
then = _Then()
