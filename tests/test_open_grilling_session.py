from pathlib import Path

from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import Scenario, given, then, when

ISSUE = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(7))


def test_when_an_escalation_names_its_channel(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(
        scenario, issue=ISSUE, titled="Sharpen the spec", body="Please. Grill in: #specs here."
    )
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_opened(scenario, in_channel="specs", for_issue=ISSUE)


def test_when_an_escalation_omits_the_channel(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(
        scenario, issue=ISSUE, titled="Sharpen the spec", body="No directive in this body."
    )
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_opened(scenario, in_channel="C_FALLBACK", for_issue=ISSUE)


def test_when_the_issue_repo_cannot_be_cloned(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_issue_repo_will_not_clone(scenario, issue=ISSUE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)
