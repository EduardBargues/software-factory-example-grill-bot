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


def test_when_no_issue_awaits_grilling(scenario: Scenario) -> None:
    given.issues_await_grilling(scenario, by_repo={})
    when.the_repos_are_polled(scenario, repos=[PYTHON_REPO, TERRAFORM_REPO])
    then.the_escalations_detected_were(scenario, expected=[])


def test_when_grill_repos_is_not_set(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.the_default_repos_are_read(scenario)
    then.the_default_polled_repos_are(
        scenario,
        repos=[
            "EduardBargues/software-factory-example-grill-bot",
        ],
    )


def test_when_grill_poll_interval_seconds_is_set(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.the_poll_interval_is_parsed(scenario, env_value="15")
    then.the_poll_interval_is(scenario, seconds=15)


def test_when_grill_poll_interval_seconds_is_not_set(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.the_poll_interval_is_parsed(scenario, env_value=None)
    then.the_poll_interval_is(scenario, seconds=60)


def test_when_grill_poll_interval_seconds_is_not_a_positive_whole_number(
    scenario: Scenario,
) -> None:
    given.no_special_setup(scenario)
    when.the_poll_interval_is_parsed(scenario, env_value="abc")
    then.the_bot_refused_to_start_naming(scenario, "GRILL_POLL_INTERVAL_SECONDS")


def test_when_grill_poll_interval_seconds_is_zero(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.the_poll_interval_is_parsed(scenario, env_value="0")
    then.the_bot_refused_to_start_naming(scenario, "GRILL_POLL_INTERVAL_SECONDS")
