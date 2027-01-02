import json
from pathlib import Path

from grill_bot.models.github import IssueNumber, IssueRef, Label, RepoName
from tests.claude_stream import SESSION_ID
from tests.dsl import (
    CHANNEL,
    OPENER_TS,
    Scenario,
    given,
    then,
    when,
)

ISSUE = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(7))


def test_when_an_escalation_names_its_channel(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(
        scenario, issue=ISSUE, titled="Sharpen the spec", body="Please. Grill in: #specs here."
    )
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_opened(
        scenario, in_channel="specs", for_issue=ISSUE, in_workdir_named="owner__repo-7"
    )


def test_when_an_escalation_omits_the_channel(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(
        scenario, issue=ISSUE, titled="Sharpen the spec", body="No directive in this body."
    )
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_opened(
        scenario, in_channel="C_FALLBACK", for_issue=ISSUE, in_workdir_named="owner__repo-7"
    )


def test_when_the_issue_repo_cannot_be_cloned(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_issue_repo_will_not_clone(scenario, issue=ISSUE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)
    then.opening_failed_with(scenario, "https://github.com/")
    then.opening_failed_with(scenario, "returned non-zero exit status 128")
    then.git_failed_saying(
        scenario, "fatal: repository 'https://github.com/owner/repo.git' not found"
    )


def test_when_cloning_the_issue_repo_takes_too_long(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_issue_repo_will_take_to_clone(scenario, issue=ISSUE, seconds=121)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)
    then.opening_failed_with(scenario, "timed out after 120 seconds")
    then.nothing_is_still_cloning(scenario)


def test_when_each_clone_takes_just_under_the_limit(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_hub_will_take_to_clone(scenario, seconds=119)
    given.the_issue_repo_will_take_to_clone(scenario, issue=ISSUE, seconds=119)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.exactly_one_opener_opened_a_session(scenario)


def test_when_the_hub_cannot_be_cloned(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_hub_will_not_clone(scenario)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)


def test_when_the_active_label_cannot_be_added(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_label_will_not_be_added(scenario, issue=ISSUE, label=Label.ACTIVE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)


def test_when_the_grill_label_cannot_be_removed(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_label_will_not_be_removed(scenario, issue=ISSUE, label=Label.GRILL)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(
        scenario, for_issue=ISSUE, labelled=(Label.GRILL, Label.ACTIVE)
    )


def test_when_the_opener_cannot_be_posted(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.slack_will_refuse_the_opener(scenario)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE)


def test_when_the_label_cannot_be_swapped_back(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.slack_will_refuse_the_opener(scenario)
    given.the_label_will_not_be_added(scenario, issue=ISSUE, label=Label.GRILL)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_grilling_session_was_not_opened(scenario, for_issue=ISSUE, labelled=(Label.ACTIVE,))
    then.opening_failed_with(scenario, "channel_not_found")
    then.the_failures_logged_were(scenario, "channel_not_found", "Resource not accessible")
    then.the_failures_logged_said(
        scenario,
        "posting the opener for owner/repo#7 failed",
        "restoring the agent:grill-with-docs label on owner/repo#7 failed",
    )


def test_when_the_session_file_cannot_be_written(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Test issue", body="Test body")
    given.the_session_file_will_not_be_written(scenario)
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel=CHANNEL, workdir_base=tmp_path
    )
    when.the_bot_is_mentioned(scenario, in_thread=OPENER_TS, with_answer="let's start")
    then.the_grilling_started(
        scenario,
        "What problem does this solve?",
        in_thread=OPENER_TS,
        with_session_id=SESSION_ID,
    )
    then.the_failures_logged_were(scenario, "No space left on device")
    then.the_failures_logged_said(scenario, "writing session.json for owner/repo#7 failed")


def test_when_an_escalation_with_a_live_session_is_opened_again(
    scenario: Scenario, tmp_path: Path
) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    given.the_session_repo_will_hold(scenario, "notes.md")
    given.the_escalation_will_ask_again(scenario, issue=ISSUE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_first_session_workdir_still_held(scenario, "repo/notes.md", among_sessions=2)


def test_when_opening_again_fails_beside_a_live_session(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    given.the_session_repo_will_hold(scenario, "notes.md")
    given.the_escalation_will_ask_again(scenario, issue=ISSUE)
    given.the_issue_repo_will_not_clone(scenario, issue=ISSUE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.the_first_session_workdir_still_held(scenario, "repo/notes.md", among_sessions=1)


def test_when_an_escalation_is_opened_again_after_a_failure(
    scenario: Scenario, tmp_path: Path
) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Test issue", body="Test body")
    given.the_issue_repo_will_not_clone(scenario, issue=ISSUE)
    given.claude_will_reply(scenario, "What problem does this solve?")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel=CHANNEL, workdir_base=tmp_path
    )
    given.the_issue_repo_will_clone_again(scenario, issue=ISSUE)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel=CHANNEL, workdir_base=tmp_path
    )
    when.the_bot_is_mentioned(scenario, in_thread=OPENER_TS, with_answer="let's start")
    then.exactly_one_opener_opened_a_session(scenario)
    then.the_grilling_started(
        scenario,
        "What problem does this solve?",
        in_thread=OPENER_TS,
        with_session_id=SESSION_ID,
    )


def test_the_session_file_records_the_pending_session(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    meta = {
        "slack_thread": {"channel": "C_FALLBACK", "thread_ts": OPENER_TS},
        "issue": {"repo": "owner/repo", "number": 7},
        "claude_session": {"id": None},
    }
    session_file = scenario.sessions[0].workdir / "session.json"
    assert session_file.read_text() == json.dumps(meta, indent=2)


def test_when_the_workdir_base_does_not_exist_yet(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path / "a" / "b"
    )
    then.exactly_one_opener_opened_a_session(scenario)


def test_when_the_hub_clone_cannot_be_fully_removed(scenario: Scenario, tmp_path: Path) -> None:
    given.an_escalation_to_open(scenario, issue=ISSUE, titled="Sharpen the spec", body="Please.")
    given.the_hub_clone_will_not_be_removed(scenario)
    when.the_escalation_is_opened(
        scenario, issue=ISSUE, default_channel="C_FALLBACK", workdir_base=tmp_path
    )
    then.exactly_one_opener_opened_a_session(scenario)
    assert (scenario.sessions[0].workdir / ".claude" / "skills" / "grilling").is_dir()
