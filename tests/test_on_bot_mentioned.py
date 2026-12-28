import pytest
from slack_sdk.errors import SlackApiError

from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from grill_bot.use_cases.on_bot_mentioned import (
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    on_bot_mentioned,
)
from tests.dsl import GITHUB_TOKEN, SESSION_ID, Scenario, given, then, when

THREAD_TS = "123.456"
OTHER_THREAD_TS = "999.999"
ISSUE_REF = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(42))


def test_when_the_first_mention_starts_the_grilling(scenario: Scenario) -> None:
    given.a_pending_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="let's start")
    then.the_grilling_started(
        scenario,
        "What problem does this solve?",
        in_thread=THREAD_TS,
        with_session_id=SESSION_ID,
    )


def test_when_mentioned_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(
        scenario,
        in_thread=THREAD_TS,
        issue=ISSUE_REF,
        session_id=SESSION_ID,
    )
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_answered(
        scenario,
        "What problem does this solve?",
        in_thread=THREAD_TS,
        with_session_id=SESSION_ID,
        with_answer="ready",
    )


def test_when_a_turn_fails(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_fail(scenario)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_reported_a_failure(scenario, in_thread=THREAD_TS)


def test_when_mentioned_outside_a_session(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OTHER_THREAD_TS, with_answer="hi")
    then.the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        scenario, in_thread=OTHER_THREAD_TS
    )


def test_when_mentioned_with_no_answer(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="")
    then.the_bot_nudged_the_empty_mention(scenario, in_thread=THREAD_TS)


def test_when_a_turn_uses_a_sub_agent(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_use_a_sub_agent(
        scenario,
        saying_before="Let me check the code.",
        reporting="Internal report: 14 files read.",
        saying_after="What problem does this solve?",
    )
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(scenario, "Let me check the code.\n\nWhat problem does this solve?")


def _mention(scenario: Scenario, event: dict[str, object], context: dict[str, object]) -> None:
    on_bot_mentioned(scenario.client, GITHUB_TOKEN, scenario.sessions, event, context)


def test_when_a_mention_starts_a_thread(scenario: Scenario) -> None:
    event: dict[str, object] = {"channel": "C1", "ts": "7.7", "text": "<@UBOT> hi", "user": "U1"}
    _mention(scenario, event, {"team_id": "T1"})
    scenario.client.chat_postMessage.assert_called_once_with(
        channel="C1", text=OUT_OF_SESSION_MESSAGE, thread_ts="7.7"
    )


def test_when_a_mention_has_no_text(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    event: dict[str, object] = {"channel": "C1", "thread_ts": THREAD_TS, "ts": "7.7", "user": "U1"}
    _mention(scenario, event, {"team_id": "T1"})
    scenario.client.chat_postMessage.assert_called_once_with(
        channel="C1", text=NUDGE_MESSAGE, thread_ts=THREAD_TS
    )


def test_when_a_mention_has_no_channel_or_ts(scenario: Scenario) -> None:
    given.slack_will_refuse_the_opener(scenario)
    with pytest.raises(SlackApiError, match="channel_not_found"):
        _mention(scenario, {}, {})
    scenario.client.chat_postMessage.assert_called_once_with(
        channel="", text=OUT_OF_SESSION_MESSAGE, thread_ts=""
    )


@pytest.mark.parametrize(
    ("sender", "context", "user", "team"),
    [
        ({"user": "U1", "team": "T_EVENT"}, {"team_id": "T_CONTEXT"}, "U1", "T_CONTEXT"),
        ({"user": "U1", "team": "T_EVENT"}, {}, "U1", "T_EVENT"),
        ({"user": "U1", "team": "T_EVENT"}, {"team_id": None}, "U1", "T_EVENT"),
        ({}, {}, "", ""),
    ],
)
def test_the_turn_streams_to_whoever_sent_the_mention(
    scenario: Scenario,
    sender: dict[str, object],
    context: dict[str, object],
    user: str,
    team: str,
) -> None:
    given.a_pending_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    message = {"channel": "C1", "thread_ts": THREAD_TS, "ts": "7.7", "text": "<@UBOT> go"}
    _mention(scenario, {**message, **sender}, context)
    scenario.client.chat_startStream.assert_called_once_with(
        channel="C1", thread_ts=THREAD_TS, recipient_user_id=user, recipient_team_id=team
    )
