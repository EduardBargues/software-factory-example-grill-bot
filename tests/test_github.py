from grill_bot.adapters.github import IssueRef
from tests.dsl import Scenario, given, then, when


def test_when_fetching_an_issue(scenario: Scenario) -> None:
    given.gh_will_return_the_issue(scenario, title="Ship the bot", body="Body text.")
    when.the_issue_is_fetched(scenario, issue_ref=IssueRef(repo="owner/repo", number=7))
    then.the_fetched_issue_was(scenario, title="Ship the bot", body="Body text.")
