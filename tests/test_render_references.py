from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import Scenario, given, then, when

THREAD_TS = "123.456"
ISSUE_REF = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(42))


def test_when_a_reply_cites_an_issue_by_number(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(scenario, "Does `owner/other#7` overlap with owner/repo#42?")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "Does [owner/other#7](https://github.com/owner/other/issues/7) overlap with "
        "[owner/repo#42](https://github.com/owner/repo/issues/42)?",
    )


def test_when_a_reply_cites_issue_and_pr_urls(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(
        scenario,
        "See https://github.com/owner/repo/issues/7 and https://github.com/owner/repo/pull/8.",
    )
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "See [owner/repo#7](https://github.com/owner/repo/issues/7) and "
        "[owner/repo#8](https://github.com/owner/repo/pull/8).",
    )


def test_when_a_reply_cites_code_paths(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_repo_will_hold(scenario, "src/app.py")
    given.claude_will_reply(scenario, "Compare src/app.py:12 with `repo/src/app.py:30-41`.")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "Compare [src/app.py:12](https://github.com/owner/repo/blob/HEAD/src/app.py#L12) with "
        "[`repo/src/app.py:30-41`](https://github.com/owner/repo/blob/HEAD/src/app.py#L30).",
    )


def test_when_a_reply_holds_nothing_to_link(scenario: Scenario) -> None:
    reply = (
        "See src/docs/notes#1. Retry at 10:30 against http://localhost:8080 or src/gone.py:3. "
        "Run `git blame src/app.py:1 -w`, read [the app](src/app.py:1), "
        "open https://github.com/owner/repo/issues/7#issuecomment-1\n"
        "```\nsrc/app.py:1 owner/repo#7\n```"
    )
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_repo_will_hold(scenario, "src/app.py")
    given.claude_will_reply(scenario, reply)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(scenario, reply)
