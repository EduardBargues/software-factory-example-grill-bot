from pathlib import Path

import pytest

from grill_bot.models.github import IssueNumber, IssueRef, Label, RepoName
from tests.dsl import DEFAULT_HUB_URL, Scenario, given, then, when

PYTHON_REPO = RepoName("owner/python")
TERRAFORM_REPO = RepoName("owner/terraform")
MALFORMED_REPOS = ["not-a-repo", "/repo", "owner/", "owner/repo/extra", "owner/repo/"]


def _ref(repo: str, number: int) -> IssueRef:
    return IssueRef(repo=RepoName(repo), number=IssueNumber(number))


def test_when_a_repo_has_a_grilling_escalation(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [42]})
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 42)])


def test_when_escalations_span_several_repos(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7, 9], TERRAFORM_REPO: [3]})
    when.the_bot_polls_for_escalations(
        scenario, repos=[PYTHON_REPO, TERRAFORM_REPO], workdir_base=tmp_path
    )
    then.the_grilling_sessions_opened_were(
        scenario,
        for_issues=[_ref(PYTHON_REPO, 9), _ref(PYTHON_REPO, 7), _ref(TERRAFORM_REPO, 3)],
    )
    then.the_failures_logged_were(scenario)
    then.the_bot_logged_opening(
        scenario,
        for_issues=[_ref(PYTHON_REPO, 9), _ref(PYTHON_REPO, 7), _ref(TERRAFORM_REPO, 3)],
    )


def test_when_no_issue_awaits_grilling(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [], TERRAFORM_REPO: []})
    when.the_bot_polls_for_escalations(
        scenario, repos=[PYTHON_REPO, TERRAFORM_REPO], workdir_base=tmp_path
    )
    then.the_grilling_sessions_opened_were(scenario, for_issues=[])
    then.the_failures_logged_were(scenario)


def test_when_an_escalation_is_closed(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [42]})
    given.a_closed_escalation(scenario, issue=_ref(PYTHON_REPO, 41))
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 42)])


def test_when_an_escalation_is_already_opened(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [42]})
    given.an_opened_escalation(scenario, issue=_ref(PYTHON_REPO, 43))
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 42)])


def test_when_grill_repos_is_not_set(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.the_default_repos_are_read(scenario)
    then.the_default_polled_repos_are(
        scenario,
        repos=[RepoName("EduardBargues/software-factory-example-grill-bot")],
    )


@pytest.mark.parametrize("raw", [*MALFORMED_REPOS, f"{PYTHON_REPO},not-a-repo"])
def test_when_grill_repos_has_bad_format(scenario: Scenario, raw: str) -> None:
    given.no_special_setup(scenario)
    when.grill_repos_env_is_parsed(scenario, raw)
    then.startup_was_rejected_naming(scenario, "GRILL_REPOS")


def test_when_grill_repos_is_empty(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.grill_repos_env_is_parsed(scenario, "")
    then.startup_was_rejected_saying(scenario, "GRILL_REPOS must list at least one repo")


def test_a_bad_repo_is_named_in_the_rejection(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.grill_repos_env_is_parsed(scenario, "not-a-repo")
    then.startup_was_rejected_saying(scenario, "GRILL_REPOS must be owner/repo, got: 'not-a-repo'")
    when.hub_repo_env_is_parsed(scenario, "owner/")
    then.startup_was_rejected_saying(scenario, "GRILL_HUB_REPO must be owner/repo, got: 'owner/'")


def test_when_hub_repo_is_not_set(scenario: Scenario) -> None:
    given.no_special_setup(scenario)
    when.hub_repo_env_is_parsed(scenario, None)
    then.the_default_hub_url_is(scenario, url=DEFAULT_HUB_URL)


@pytest.mark.parametrize("raw", MALFORMED_REPOS)
def test_when_hub_repo_has_bad_format(scenario: Scenario, raw: str) -> None:
    given.no_special_setup(scenario)
    when.hub_repo_env_is_parsed(scenario, raw)
    then.startup_was_rejected_naming(scenario, "GRILL_HUB_REPO")


def test_when_an_escalation_cannot_be_opened(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7, 9], TERRAFORM_REPO: [3]})
    given.the_label_will_not_be_added(scenario, issue=_ref(PYTHON_REPO, 9), label=Label.ACTIVE)
    when.the_bot_polls_for_escalations(
        scenario, repos=[PYTHON_REPO, TERRAFORM_REPO], workdir_base=tmp_path
    )
    then.the_grilling_sessions_opened_were(
        scenario, for_issues=[_ref(PYTHON_REPO, 7), _ref(TERRAFORM_REPO, 3)]
    )
    then.the_failures_logged_were(scenario, "Resource not accessible")
    then.the_failures_logged_said(
        scenario, f"opening the grilling session for {PYTHON_REPO}#9 failed"
    )


def test_when_a_clone_takes_too_long(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7], TERRAFORM_REPO: [3]})
    given.the_issue_repo_will_take_to_clone(scenario, issue=_ref(PYTHON_REPO, 7), seconds=3600)
    when.the_bot_polls_for_escalations(
        scenario, repos=[PYTHON_REPO, TERRAFORM_REPO], workdir_base=tmp_path
    )
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(TERRAFORM_REPO, 3)])
    then.the_failures_logged_were(scenario, "timed out after 120 seconds")
    then.the_failures_logged_said(
        scenario, f"opening the grilling session for {PYTHON_REPO}#7 failed"
    )


def test_when_github_fails_for_one_repo(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7], TERRAFORM_REPO: [3]})
    given.github_will_fail_to_list_issues(scenario, repo=PYTHON_REPO)
    when.the_bot_polls_for_escalations(
        scenario, repos=[PYTHON_REPO, TERRAFORM_REPO], workdir_base=tmp_path
    )
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(TERRAFORM_REPO, 3)])
    then.the_failures_logged_were(scenario, "too many 502 error responses")
    then.the_failures_logged_said(scenario, f"listing escalations in {PYTHON_REPO} failed")


def test_when_github_recovers_after_a_failed_poll(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7]})
    given.github_will_fail_to_list_issues(scenario, repo=PYTHON_REPO)
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    given.github_will_list_issues_again(scenario, repo=PYTHON_REPO)
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 7)])
    then.the_failures_logged_were(scenario, "too many 502 error responses")


def test_when_a_failed_escalation_is_polled_again(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7]})
    given.the_issue_repo_will_not_clone(scenario, issue=_ref(PYTHON_REPO, 7))
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    given.the_issue_repo_will_clone_again(scenario, issue=_ref(PYTHON_REPO, 7))
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 7)])
    then.the_failures_logged_said(
        scenario, f"opening the grilling session for {PYTHON_REPO}#7 failed"
    )


def test_when_an_escalation_refused_by_slack_is_polled_again(
    scenario: Scenario, tmp_path: Path
) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7]})
    given.slack_will_refuse_the_opener(scenario)
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    when.the_bot_polls_for_escalations(scenario, repos=[PYTHON_REPO], workdir_base=tmp_path)
    then.the_grilling_sessions_opened_were(scenario, for_issues=[_ref(PYTHON_REPO, 7)])
    then.the_failures_logged_were(scenario, "channel_not_found")
    then.the_failures_logged_said(
        scenario, f"opening the grilling session for {PYTHON_REPO}#7 failed"
    )


def test_polling_repeats_every_minute(scenario: Scenario, tmp_path: Path) -> None:
    given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [7]})
    waits: list[float] = []

    def wait(seconds: float) -> None:
        waits.append(seconds)
        then.the_grilling_sessions_opened_were(
            scenario, for_issues=[_ref(PYTHON_REPO, 7), _ref(PYTHON_REPO, 8)][: len(waits)]
        )
        if len(waits) == 2:
            raise KeyboardInterrupt
        given.issues_await_grilling(scenario, by_repo={PYTHON_REPO: [8]})

    scenario.mocker.patch("time.sleep", side_effect=wait)
    with pytest.raises(KeyboardInterrupt):
        when.the_bot_keeps_polling_for_escalations(
            scenario, repos=[PYTHON_REPO], workdir_base=tmp_path
        )
    assert waits == [60, 60]
