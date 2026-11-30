"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tests describe domain scenarios — what the bot does when mentioned — not adapter mechanics or
internal helpers. The adapters (GitHub, Slack, Claude) are the I/O boundary, mocked once per
Scenario; a scenario asserts the behaviour (which message the bot posts, whether a turn ran and
what it read, how it reacts). Conditions that always hold together live under one verb. Tense by
role: given → future, when → present, then → past.
"""

from collections.abc import Sequence

from pytest_mock import MockerFixture, MockType

from grill_bot.use_case_on_bot_mentioned import (
    DONE_REACTION,
    FAILED_REACTION,
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    TURN_FAILED_MESSAGE,
    WORKING_REACTION,
    IssueRef,
    Mention,
    on_bot_mentioned,
)

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
GH_TOKEN = "test-token"
MESSAGE_TS = "msg.001"  # the human's @mention message (what the bot reacts to)


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body."""

    def __init__(self, mocker: MockerFixture) -> None:
        self.client: MockType = mocker.MagicMock()
        self.owned: dict[str, IssueRef] = {}
        self.post_message: MockType = mocker.patch("grill_bot.adapters.slack.post_message")
        self.run_turn: MockType = mocker.patch("grill_bot.adapters.claude.run_turn")
        self.fetch_issue: MockType = mocker.patch("grill_bot.adapters.github.fetch_issue")
        self.fetch_thread: MockType = mocker.patch("grill_bot.adapters.slack.fetch_thread")
        self.add_reaction: MockType = mocker.patch("grill_bot.adapters.slack.add_reaction")
        self.remove_reaction: MockType = mocker.patch("grill_bot.adapters.slack.remove_reaction")


class _Given:
    def an_active_grilling_session(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        issue: IssueRef,
        content: tuple[str, str] = ("Ship the bot", "We need a grill bot."),
        thread: Sequence[tuple[str, bool]] = (("Session started", True),),
    ) -> None:
        scenario.owned[in_thread] = issue
        scenario.fetch_issue.return_value = content
        scenario.fetch_thread.return_value = list(thread)

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.run_turn.return_value = reply

    def claude_will_fail(self, scenario: Scenario) -> None:
        scenario.run_turn.side_effect = RuntimeError("claude turn failed")


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        suffix = f" {with_answer}" if with_answer else ""
        mention = Mention(
            channel=CHANNEL,
            thread_ts=in_thread,
            message_ts=MESSAGE_TS,
            text=f"<@{BOT_USER_ID}>{suffix}",
        )
        on_bot_mentioned(scenario.client, GH_TOKEN, scenario.owned, BOT_USER_ID, mention)


class _Then:
    def the_bot_answered(
        self, scenario: Scenario, reply: str, *, in_thread: str, having_read: list[str]
    ) -> None:
        scenario.post_message.assert_called_once_with(scenario.client, CHANNEL, reply, in_thread)
        scenario.run_turn.assert_called_once()
        transcript = scenario.run_turn.call_args.args[0]
        for fragment in having_read:
            assert fragment in transcript
        scenario.add_reaction.assert_any_call(
            scenario.client, CHANNEL, MESSAGE_TS, WORKING_REACTION
        )
        scenario.add_reaction.assert_any_call(scenario.client, CHANNEL, MESSAGE_TS, DONE_REACTION)

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, TURN_FAILED_MESSAGE, in_thread
        )
        scenario.run_turn.assert_called_once()
        scenario.add_reaction.assert_any_call(
            scenario.client, CHANNEL, MESSAGE_TS, WORKING_REACTION
        )
        scenario.add_reaction.assert_any_call(scenario.client, CHANNEL, MESSAGE_TS, FAILED_REACTION)

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, OUT_OF_SESSION_MESSAGE, in_thread
        )
        scenario.run_turn.assert_not_called()

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, NUDGE_MESSAGE, in_thread
        )
        scenario.run_turn.assert_not_called()


given = _Given()
when = _When()
then = _Then()
