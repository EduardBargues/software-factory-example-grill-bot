from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import SESSION_ID, Scenario, given, then, when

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
