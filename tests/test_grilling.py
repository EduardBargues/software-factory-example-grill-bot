from grill_bot.grilling import Message
from tests.dsl import Scenario, given, then, when


def test_when_building_a_transcript(scenario: Scenario) -> None:
    given.the_issue_is(scenario, title="Ship the bot", body="We need a grill bot.")
    given.the_thread_has(
        scenario,
        [
            Message(text="Session started", is_bot=True),
            Message(text="use sockets", is_bot=False),
        ],
    )
    when.the_transcript_is_built(scenario)
    then.the_transcript_included(scenario, "# Ship the bot")
    then.the_transcript_included(scenario, "We need a grill bot.")
    then.the_transcript_included(scenario, "[bot] Session started")
    then.the_transcript_included(scenario, "[user] use sockets")
