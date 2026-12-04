from grill_bot.use_case_on_bot_mentioned import IssueRef
from tests.dsl import Scenario, given, then, when

PYTHON = "owner/python"
TERRAFORM = "owner/terraform"


def test_when_a_repo_has_a_grilling_escalation(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON: [42]})
    when.the_repos_are_polled(scenario, repos=[PYTHON])
    then.the_escalations_detected_were(scenario, expected=[IssueRef(repo=PYTHON, number=42)])


def test_when_escalations_span_several_repos(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON: [7, 9], TERRAFORM: [3]})
    when.the_repos_are_polled(scenario, repos=[PYTHON, TERRAFORM])
    then.the_escalations_detected_were(
        scenario,
        expected=[
            IssueRef(repo=PYTHON, number=7),
            IssueRef(repo=PYTHON, number=9),
            IssueRef(repo=TERRAFORM, number=3),
        ],
    )


def test_when_no_issue_awaits_grilling(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={})
    when.the_repos_are_polled(scenario, repos=[PYTHON, TERRAFORM])
    then.the_escalations_detected_were(scenario, expected=[])
