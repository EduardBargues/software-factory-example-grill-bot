from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import SESSION_ID, Scenario, given, then, when

THREAD = "123.456"
OTHER = "999.999"
ISSUE_REF = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(42))


def test_when_mentioned_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(
        scenario,
        in_thread=THREAD,
        issue=ISSUE_REF,
        session_id=SESSION_ID,
    )
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD, with_answer="ready")
    then.the_bot_answered(
        scenario,
        "What problem does this solve?",
        in_thread=THREAD,
        with_session_id=SESSION_ID,
        with_answer="ready",
    )


def test_when_a_turn_fails(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD, issue=ISSUE_REF)
    given.claude_will_fail(scenario)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD, with_answer="ready")
    then.the_bot_reported_a_failure(scenario, in_thread=THREAD)


def test_when_mentioned_outside_a_session(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OTHER, with_answer="hi")
    then.the_bot_said_the_mention_was_not_in_an_active_grilling_session(scenario, in_thread=OTHER)


def test_when_mentioned_with_no_answer(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD, with_answer="")
    then.the_bot_nudged_the_empty_mention(scenario, in_thread=THREAD)
