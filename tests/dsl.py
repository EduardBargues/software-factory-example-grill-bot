"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tests describe domain scenarios — what the bot does when mentioned — not adapter mechanics or
internal helpers. The adapters (GitHub, Slack, Claude) are the I/O boundary, mocked once per
Scenario; a scenario asserts the behaviour (which message the bot posts, whether a turn ran and
what it read, how it reacts). Conditions that always hold together live under one verb. Tense by
role: given → future, when → present, then → past.
"""

from pytest_mock import MockerFixture, MockType

from grill_bot.use_case_on_bot_mentioned import (
    DONE_REACTION,
    FAILED_REACTION,
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    TURN_FAILED_MESSAGE,
    WORKING_REACTION,
    GrillingSession,
    IssueRef,
    Mention,
    on_bot_mentioned,
)

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
MESSAGE_TS = "msg.001"  # the human's @mention message (what the bot reacts to)
SESSION_ID = "sess-test-abc"


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body."""

    def __init__(self, mocker: MockerFixture) -> None:
        self.client: MockType = mocker.MagicMock()
        self.sessions: list[GrillingSession] = []
        self.post_message: MockType = mocker.patch("grill_bot.adapters.slack.post_message")
        self.resume_session: MockType = mocker.patch("grill_bot.adapters.claude.resume_session")
        self.add_reaction: MockType = mocker.patch("grill_bot.adapters.slack.add_reaction")
        self.remove_reaction: MockType = mocker.patch("grill_bot.adapters.slack.remove_reaction")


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
            GrillingSession(thread_ts=in_thread, issue=issue, session_id=session_id)
        )

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.resume_session.return_value = reply

    def claude_will_fail(self, scenario: Scenario) -> None:
        scenario.resume_session.side_effect = RuntimeError("claude turn failed")


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        suffix = f" {with_answer}" if with_answer else ""
        mention = Mention(
            channel=CHANNEL,
            thread_ts=in_thread,
            message_ts=MESSAGE_TS,
            text=f"<@{BOT_USER_ID}>{suffix}",
        )
        on_bot_mentioned(scenario.client, scenario.sessions, mention)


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
        scenario.post_message.assert_called_once_with(scenario.client, CHANNEL, reply, in_thread)
        scenario.resume_session.assert_called_once_with(with_session_id, with_answer)
        scenario.add_reaction.assert_any_call(
            scenario.client, CHANNEL, MESSAGE_TS, WORKING_REACTION
        )
        scenario.add_reaction.assert_any_call(scenario.client, CHANNEL, MESSAGE_TS, DONE_REACTION)

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, TURN_FAILED_MESSAGE, in_thread
        )
        scenario.resume_session.assert_called_once()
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
        scenario.resume_session.assert_not_called()

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.post_message.assert_called_once_with(
            scenario.client, CHANNEL, NUDGE_MESSAGE, in_thread
        )
        scenario.resume_session.assert_not_called()


given = _Given()
when = _When()
then = _Then()
