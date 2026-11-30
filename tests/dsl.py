"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tests describe domain scenarios — what the bot does when mentioned — not adapter mechanics. The
adapters (GitHub, Slack, Claude) are the I/O boundary: a scenario mocks them and asserts the
behaviour (which message the bot posts). Tense by role: given → future, when → present, then → past.
"""

from pytest_mock import MockerFixture, MockType

from grill_bot.use_case_on_bot_mentioned import (
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    Issue,
    IssueRef,
    Mention,
    Message,
    build_transcript,
    on_bot_mentioned,
)

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
GH_TOKEN = "test-token"


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body."""

    def __init__(self, mocker: MockerFixture) -> None:
        self._mocker = mocker
        self.client: MockType = mocker.MagicMock()
        self.post_message: MockType = mocker.MagicMock()
        self.owned: dict[str, IssueRef] = {}
        self.issue: Issue = Issue(title="", body="")
        self.messages: list[Message] = []
        self.transcript: str = ""


class _Given:
    def an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str, with_issue: IssueRef
    ) -> None:
        scenario.owned[in_thread] = with_issue

    def the_issue_will_be(self, scenario: Scenario, *, title: str, body: str) -> None:
        scenario._mocker.patch("grill_bot.adapters.github.fetch_issue", return_value=(title, body))

    def the_thread_will_have(self, scenario: Scenario, pairs: list[tuple[str, bool]]) -> None:
        scenario._mocker.patch("grill_bot.adapters.slack.fetch_thread", return_value=pairs)

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario._mocker.patch("grill_bot.adapters.claude.run_turn", return_value=reply)

    def the_issue_is(self, scenario: Scenario, *, title: str, body: str) -> None:
        scenario.issue = Issue(title=title, body=body)

    def the_thread_is(self, scenario: Scenario, messages: list[Message]) -> None:
        scenario.messages = messages


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        self._mention(scenario, in_thread, f"<@{BOT_USER_ID}> {with_answer}")

    def the_bot_is_mentioned_with_no_answer(self, scenario: Scenario, *, in_thread: str) -> None:
        self._mention(scenario, in_thread, f"<@{BOT_USER_ID}>")

    def _mention(self, scenario: Scenario, thread_ts: str, text: str) -> None:
        scenario.post_message = scenario._mocker.patch("grill_bot.adapters.slack.post_message")
        mention = Mention(channel=CHANNEL, thread_ts=thread_ts, message_ts=thread_ts, text=text)
        on_bot_mentioned(scenario.client, GH_TOKEN, scenario.owned, BOT_USER_ID, mention)

    def the_transcript_is_built(self, scenario: Scenario) -> None:
        scenario.transcript = build_transcript(scenario.issue, scenario.messages)


class _Then:
    def the_bot_posted_the_reply(self, scenario: Scenario, reply: str, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(scenario.client, CHANNEL, reply, in_thread)

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, OUT_OF_SESSION_MESSAGE, in_thread
        )

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, NUDGE_MESSAGE, in_thread
        )

    def the_transcript_included(self, scenario: Scenario, fragment: str) -> None:
        assert fragment in scenario.transcript


given = _Given()
when = _When()
then = _Then()
