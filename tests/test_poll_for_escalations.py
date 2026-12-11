from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import Scenario, given, then, when

PYTHON_REPO = "owner/python"
TERRAFORM_REPO = "owner/terraform"


def _ref(repo: str, number: int) -> IssueRef:
    return IssueRef(repo=RepoName(repo), number=IssueNumber(number))


def test_when_a_repo_has_a_grilling_escalation(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [42]})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO])
    then.the_escalations_detected_were(scenario, expected=[_ref(PYTHON_REPO, 42)])


def test_when_escalations_span_several_repos(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7, 9], TERRAFORM_REPO: [3]})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO, TERRAFORM_REPO])
    then.the_escalations_detected_were(
        scenario,
        expected=[_ref(PYTHON_REPO, 7), _ref(PYTHON_REPO, 9), _ref(TERRAFORM_REPO, 3)],
    )


def test_when_a_repo_is_listed_twice(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [42]})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO, PYTHON_REPO])
    then.the_escalations_detected_were(scenario, expected=[_ref(PYTHON_REPO, 42)])


def test_when_a_repo_is_listed_twice_amid_distinct_repos(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7], TERRAFORM_REPO: [3]})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO, TERRAFORM_REPO, PYTHON_REPO])
    then.the_escalations_detected_were(
        scenario,
        expected=[_ref(PYTHON_REPO, 7), _ref(TERRAFORM_REPO, 3)],
    )


def test_when_no_issue_awaits_grilling(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO, TERRAFORM_REPO])
    then.the_escalations_detected_were(scenario, expected=[])
