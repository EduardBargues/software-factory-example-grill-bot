from grill_bot.use_case_on_bot_mentioned import IssueRef, Message
from tests.dsl import Scenario, given, then, when

OWNED = "123.456"
OTHER = "999.999"
ISSUE_REF = IssueRef(repo="owner/repo", number=42)


def test_when_mentioned_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    given.the_issue_will_be(scenario, title="Ship the bot", body="We need a grill bot.")
    given.the_thread_will_have(scenario, [("Session started", True), ("ready", False)])
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="ready")
    then.the_bot_posted_the_reply(scenario, "What problem does this solve?", in_thread=OWNED)


def test_when_mentioned_outside_a_session(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OTHER, with_answer="hi")
    then.the_bot_said_the_mention_was_not_in_an_active_grilling_session(scenario, in_thread=OTHER)


def test_when_mentioned_with_no_answer(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned_with_no_answer(scenario, in_thread=OWNED)
    then.the_bot_nudged_the_empty_mention(scenario, in_thread=OWNED)


def test_when_building_a_transcript(scenario: Scenario) -> None:
    given.the_issue_is(scenario, title="Ship the bot", body="We need a grill bot.")
    given.the_thread_is(
        scenario,
        [Message(text="Session started", is_bot=True), Message(text="use sockets", is_bot=False)],
    )
    when.the_transcript_is_built(scenario)
    then.the_transcript_included(scenario, "# Ship the bot")
    then.the_transcript_included(scenario, "We need a grill bot.")
    then.the_transcript_included(scenario, "[bot] Session started")
    then.the_transcript_included(scenario, "[user] use sockets")
