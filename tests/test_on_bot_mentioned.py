from grill_bot.use_case_on_bot_mentioned import IssueRef
from tests.dsl import Scenario, given, then, when

OWNED = "123.456"
OTHER = "999.999"
ISSUE_REF = IssueRef(repo="owner/repo", number=42)


def test_when_mentioned_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(
        scenario,
        in_thread=OWNED,
        issue=ISSUE_REF,
        content=("Ship the bot", "We need a grill bot."),
        thread=[("Session started", True), ("use sockets", False)],
    )
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="ready")
    then.the_bot_answered(
        scenario,
        "What problem does this solve?",
        in_thread=OWNED,
        having_read=["Ship the bot", "use sockets"],
    )


def test_when_a_turn_fails(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, issue=ISSUE_REF)
    given.claude_will_fail(scenario)
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="ready")
    then.the_bot_reported_a_failure(scenario, in_thread=OWNED)


def test_when_mentioned_outside_a_session(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OTHER, with_answer="hi")
    then.the_bot_said_the_mention_was_not_in_an_active_grilling_session(scenario, in_thread=OTHER)


def test_when_mentioned_with_no_answer(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="")
    then.the_bot_nudged_the_empty_mention(scenario, in_thread=OWNED)


def test_when_a_turn_reply_contains_github_refs(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, issue=ISSUE_REF)
    given.claude_will_reply(
        scenario,
        "See owner/repo#42 and https://github.com/owner/repo/pull/7 and src/bot.py:14.",
    )
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="ready")
    then.the_bot_answered(
        scenario,
        "See <https://github.com/owner/repo/issues/42|owner/repo#42>"
        " and <https://github.com/owner/repo/pull/7|owner/repo#7>"
        " and <https://github.com/owner/repo/blob/main/src/bot.py#L14|src/bot.py:14>.",
        in_thread=OWNED,
        having_read=[],
    )
