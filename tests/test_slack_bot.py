from grill_bot.adapters.slack_bot import IssueRef
from tests.dsl import Scenario, given, then, when

OWNED = "123.456"
OTHER = "999.999"
CHANNEL = "#grill"
ISSUE_REF = IssueRef(repo="owner/repo", number=42)


def test_when_opening_a_grilling_session(scenario: Scenario) -> None:
    given.the_bot_will_open_a_grilling_session(scenario, reporting_ts=OWNED)
    when.the_bot_opens_a_grilling_session(scenario, in_channel=CHANNEL)
    then.the_bot_opened_a_grilling_session(scenario, owning_thread=OWNED, in_channel=CHANNEL)


def test_when_mentioned_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OWNED, with_answer="yes, ship it")
    then.the_bot_submitted_a_turn(scenario)


def test_when_mentioned_in_an_unowned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned(scenario, in_thread=OTHER, with_answer="hi")
    then.the_bot_said_it_was_out_of_session(scenario, in_thread=OTHER)


def test_when_mentioned_with_no_answer(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned_with_no_answer(scenario, in_thread=OWNED)
    then.the_bot_nudged_the_empty_mention(scenario, in_thread=OWNED)


def test_when_a_duplicate_event_is_received(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_receives_the_same_event_twice(scenario, in_thread=OWNED)
    then.the_bot_submitted_only_one_turn(scenario)


def test_when_a_second_mention_arrives_while_a_turn_is_in_flight(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    when.the_bot_is_mentioned_twice_in_quick_succession(scenario, in_thread=OWNED)
    then.the_bot_submitted_only_one_turn(scenario)


def test_when_a_claude_turn_runs_in_an_owned_thread(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=OWNED, with_issue=ISSUE_REF)
    given.the_issue_body_is(scenario, "What should we build?")
    given.the_transcript_is(scenario, messages=[])
    given.claude_will_reply(scenario, "Here is my Sonnet reply.")
    when.the_bot_runs_a_turn(scenario, in_thread=OWNED, in_channel=CHANNEL)
    then.the_bot_posted_the_claude_reply(
        scenario, "Here is my Sonnet reply.", in_thread=OWNED, in_channel=CHANNEL
    )
