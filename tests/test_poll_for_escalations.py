from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import Scenario, given, then, when

PYTHON = "owner/python"
TERRAFORM = "owner/terraform"


def _ref(repo: str, number: int) -> IssueRef:
    return IssueRef(repo=RepoName(repo), number=IssueNumber(number))


def test_when_a_repo_has_a_grilling_escalation(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON: [42]})
    when.the_repos_are_polled(scenario, repos=[PYTHON])
    then.the_escalations_detected_were(scenario, expected=[_ref(PYTHON, 42)])


def test_when_escalations_span_several_repos(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON: [7, 9], TERRAFORM: [3]})
    when.the_repos_are_polled(scenario, repos=[PYTHON, TERRAFORM])
    then.the_escalations_detected_were(
        scenario,
        expected=[_ref(PYTHON, 7), _ref(PYTHON, 9), _ref(TERRAFORM, 3)],
    )


def test_when_no_issue_awaits_grilling(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={})
    when.the_repos_are_polled(scenario, repos=[PYTHON, TERRAFORM])
    then.the_escalations_detected_were(scenario, expected=[])
