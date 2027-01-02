from grill_bot.models.github import IssueNumber, IssueRef, RepoName
from tests.dsl import Scenario, given, then, when

THREAD_TS = "123.456"
ISSUE_REF = IssueRef(repo=RepoName("owner/repo"), number=IssueNumber(42))


def test_when_a_reply_points_at_an_issue_by_number(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(scenario, "Does `owner/other#7` overlap with owner/repo#42?")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "Does [owner/other#7](https://github.com/owner/other/issues/7) overlap with "
        "[owner/repo#42](https://github.com/owner/repo/issues/42)?",
    )


def test_when_a_reply_points_at_issue_and_pr_urls(scenario: Scenario) -> None:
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


def test_when_a_reply_points_at_code_paths(scenario: Scenario) -> None:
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


def test_when_a_reply_points_outside_the_repo_clone(scenario: Scenario) -> None:
    reply = "See ../session.json:1, repo/../session.json:1, escape.json:1 and .git/config:1."
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_workdir_will_hold(scenario, "session.json")
    given.the_session_repo_will_hold(scenario, ".git/config")
    given.the_session_repo_will_symlink(scenario, "escape.json", to="../session.json")
    given.claude_will_reply(scenario, reply)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(scenario, reply)


def test_when_a_reply_holds_an_overlong_path(scenario: Scenario) -> None:
    reply = f"See {'a' * 300}.py:1."
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(scenario, reply)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(scenario, reply)


def test_when_a_reply_holds_links_and_code_already(scenario: Scenario) -> None:
    reply = (
        "Read <https://github.com/owner/repo/issues/7> or "
        "<https://github.com/owner/repo/pull/8|owner/repo#8>, "
        "then [see [1]](src/app.py:1) and [the\napp](src/app.py:1).\n"
        "``echo ` src/app.py:1``\n"
        "~~~\nsrc/app.py:1\n~~~\n"
        "````\n```\nowner/repo#7\n```\n````"
    )
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_repo_will_hold(scenario, "src/app.py")
    given.claude_will_reply(scenario, reply)
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(scenario, reply)


def test_when_a_reply_italicises_references(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(
        scenario,
        "_owner/repo#7_ and _https://github.com/owner/repo/pull/8_, not my_owner/repo#7",
    )
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "_[owner/repo#7](https://github.com/owner/repo/issues/7)_ and "
        "_[owner/repo#8](https://github.com/owner/repo/pull/8)_, not my_owner/repo#7",
    )


def test_when_a_reply_points_at_a_path_with_symbols(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_repo_will_hold(scenario, "@types/a+b/[id].ts")
    given.claude_will_reply(scenario, "[@types/a+b/[id].ts:3]")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "[[@types/a+b/[id].ts:3]"
        "(https://github.com/owner/repo/blob/HEAD/%40types/a%2Bb/%5Bid%5D.ts#L3)]",
    )


def test_when_a_reply_links_a_site_before_a_reference(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.claude_will_reply(scenario, "Per https://example.com/doc, owner/repo#7 is next.")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario,
        "Per https://example.com/doc, [owner/repo#7](https://github.com/owner/repo/issues/7) "
        "is next.",
    )


def test_when_the_clone_holds_a_repo_link_out_of_it(scenario: Scenario) -> None:
    given.an_active_grilling_session(scenario, in_thread=THREAD_TS, issue=ISSUE_REF)
    given.the_session_repo_will_hold(scenario, "app.py")
    given.the_session_repo_will_symlink(scenario, "repo", to="..")
    given.claude_will_reply(scenario, "See repo/app.py:3.")
    when.the_bot_is_mentioned(scenario, in_thread=THREAD_TS, with_answer="ready")
    then.the_bot_streamed(
        scenario, "See [repo/app.py:3](https://github.com/owner/repo/blob/HEAD/app.py#L3)."
    )
