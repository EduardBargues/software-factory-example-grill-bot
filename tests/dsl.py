import json
import logging
import re
from collections.abc import Callable
from pathlib import Path
from subprocess import CalledProcessError, TimeoutExpired

from github import GithubException
from pytest import LogCaptureFixture
from pytest_mock import MockerFixture, MockType
from slack_sdk.errors import SlackApiError

from grill_bot.config import GrillConfig, parse_grill_repos, parse_hub_repo
from grill_bot.models.claude import ClaudeSession, SessionId
from grill_bot.models.domain import GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueNumber, IssueRef, Label, RepoName
from grill_bot.models.slack import (
    ChannelId,
    Reaction,
    SlackThread,
    ThreadTs,
    UserId,
)
from grill_bot.use_cases.on_bot_mentioned import (
    NUDGE_MESSAGE,
    OUT_OF_SESSION_MESSAGE,
    TURN_FAILED_MESSAGE,
    on_bot_mentioned,
)
from grill_bot.use_cases.open_grilling_session import open_grilling_session
from grill_bot.use_cases.poll_for_escalations import (
    keep_polling_for_escalations,
    poll_for_escalations,
)
from tests.claude_stream import (
    SESSION_ID,
    assistant_event,
    stream_lines,
    text_block,
    tool_result_event,
    tool_use,
    turn_lines,
)
from tests.fakes import (
    FakeClaude,
    FakeFullDisk,
    FakeGit,
    FakeGitHub,
    FakeMessages,
    FakeReactions,
    FakeStreams,
    repo_url,
)

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
MESSAGE_TS = "msg.001"
GITHUB_TOKEN = "ghp-test"
OPENER_TS = "opener.ts.001"
STREAM_TS = "stream.ts.001"
USER_ID = "U_HUMAN"
TEAM_ID = "T_WORKSPACE"
GRILLING_MODEL = "claude-opus-5-6"
CLAUDE_PATH = "/usr/bin/claude"
SUB_AGENT_CALL_ID = "toolu_sub_agent"
HUB_URL = CloneUrl("https://github.com/owner/hub.git")


DEFAULT_HUB_URL = CloneUrl(
    "https://github.com/EduardBargues/software-factory-example-home-repo.git"
)


class Scenario:
    def __init__(self, mocker: MockerFixture, workdir_base: Path, logs: LogCaptureFixture) -> None:
        self.mocker = mocker
        self.workdir_base = workdir_base
        self.logs = logs
        self.client: MockType = mocker.MagicMock()
        self.sessions: list[GrillingSession] = []
        self.default_repos: list[RepoName] = []
        self.parsed_hub_url: CloneUrl | None = None
        self.parse_error: ValueError | None = None
        self.open_error: Exception | None = None
        logs.set_level(logging.INFO)
        self.claude = FakeClaude(CLAUDE_PATH)
        self.claude.stdout = stream_lines("")
        mocker.patch("grill_bot.adapters.claude.shutil.which", self.claude.which)
        mocker.patch("grill_bot.adapters.claude.subprocess.Popen", self.claude.popen)
        mocker.patch("grill_bot.adapters.claude.threading.Timer", self.claude.timer)
        self.streams = FakeStreams(STREAM_TS)
        self.client.chat_startStream.side_effect = self.streams.start
        self.client.chat_appendStream.side_effect = self.streams.append
        self.client.chat_stopStream.side_effect = self.streams.stop
        self.github = FakeGitHub(GITHUB_TOKEN)
        mocker.patch("grill_bot.adapters.github.Github", self.github.connect)
        self.messages = FakeMessages(OPENER_TS)
        self.client.chat_postMessage.side_effect = self.messages.post
        self.reactions = FakeReactions()
        self.client.reactions_add.side_effect = self.reactions.add
        self.client.reactions_remove.side_effect = self.reactions.remove
        self.git = FakeGit(self.github, HUB_URL)
        self.git_popen: MockType = mocker.patch("grill_bot.adapters.git.Popen")
        self.git_popen.side_effect = self.git.popen
        mocker.patch("grill_bot.adapters.git.killpg", self.git.killpg)


class _Given:
    def no_special_setup(self, scenario: Scenario) -> None:
        pass

    def an_active_grilling_session(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        issue: IssueRef,
        session_id: str = SESSION_ID,
    ) -> None:
        scenario.sessions.append(
            GrillingSession(
                slack_thread=SlackThread(channel=ChannelId(CHANNEL), thread_ts=ThreadTs(in_thread)),
                issue=issue,
                claude_session=ClaudeSession(id=SessionId(session_id)),
                workdir=scenario.workdir_base / in_thread,
            )
        )

    def a_pending_grilling_session(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        issue: IssueRef,
        approvers: frozenset[UserId] = frozenset(),
    ) -> None:
        scenario.github.add_issue(issue, label=Label.ACTIVE)
        scenario.sessions.append(
            GrillingSession(
                slack_thread=SlackThread(channel=ChannelId(CHANNEL), thread_ts=ThreadTs(in_thread)),
                issue=issue,
                claude_session=None,
                workdir=scenario.workdir_base / in_thread,
                approvers=approvers,
            )
        )

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.claude.stdout = stream_lines(reply)

    def claude_will_use_a_sub_agent(
        self, scenario: Scenario, *, saying_before: str, reporting: str, saying_after: str
    ) -> None:
        scenario.claude.stdout = turn_lines(
            assistant_event(text_block(saying_before)),
            assistant_event(tool_use(SUB_AGENT_CALL_ID)),
            assistant_event(text_block(reporting), parent_tool_use_id=SUB_AGENT_CALL_ID),
            tool_result_event(SUB_AGENT_CALL_ID, reporting),
            assistant_event(text_block(saying_after)),
            result=saying_after,
        )

    def the_session_repo_will_hold(self, scenario: Scenario, path: str) -> None:
        self.the_session_workdir_will_hold(scenario, f"repo/{path}")

    def the_session_workdir_will_hold(self, scenario: Scenario, path: str) -> None:
        file = scenario.sessions[0].workdir / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("")

    def the_session_repo_will_symlink(self, scenario: Scenario, path: str, *, to: str) -> None:
        link = scenario.sessions[0].workdir / "repo" / path
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(to)

    def claude_will_fail(self, scenario: Scenario, *, saying: str = "") -> None:
        scenario.claude.exit_code = 1
        scenario.claude.stderr = saying

    def claude_will_reply_in_blocks(self, scenario: Scenario, *blocks: str) -> None:
        events = [assistant_event(text_block(block)) for block in blocks]
        scenario.claude.stdout = turn_lines(*events, result=blocks[-1])

    def claude_will_end_without_a_result(self, scenario: Scenario) -> None:
        scenario.claude.stdout = stream_lines("Half a question")[:-1]

    def claude_will_take(self, scenario: Scenario, *, seconds: int) -> None:
        scenario.claude.seconds = seconds

    def claude_is_not_installed(self, scenario: Scenario) -> None:
        scenario.claude.installed = False

    def the_issue_has_no_body(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.github.issue(issue).body = None

    def slack_will_refuse_to_remove_reactions(self, scenario: Scenario) -> None:
        scenario.reactions.refuses_removals = True

    def the_hub_will_clone_read_only(self, scenario: Scenario) -> None:
        scenario.git.read_only.add(HUB_URL)

    def issues_await_grilling(self, scenario: Scenario, *, by_repo: dict[str, list[int]]) -> None:
        for repo, numbers in by_repo.items():
            scenario.github.add_repo(repo)
            for number in numbers:
                ref = IssueRef(repo=RepoName(repo), number=IssueNumber(number))
                scenario.github.add_issue(ref, label=Label.GRILL)

    def a_closed_escalation(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.github.add_issue(issue, label=Label.GRILL, state="closed")

    def an_opened_escalation(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.github.add_issue(issue, label=Label.ACTIVE)

    def an_escalation_to_open(
        self, scenario: Scenario, *, issue: IssueRef, titled: str, body: str
    ) -> None:
        scenario.github.add_issue(issue, label=Label.GRILL, title=titled, body=body)

    def the_issue_repo_will_not_clone(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.git.uncloneable.add(repo_url(issue.repo))

    def the_hub_will_not_clone(self, scenario: Scenario) -> None:
        scenario.git.uncloneable.add(HUB_URL)

    def the_hub_will_take_to_clone(self, scenario: Scenario, *, seconds: int) -> None:
        scenario.git.clone_seconds[HUB_URL] = seconds

    def the_issue_repo_will_take_to_clone(
        self, scenario: Scenario, *, issue: IssueRef, seconds: int
    ) -> None:
        scenario.git.clone_seconds[repo_url(issue.repo)] = seconds

    def the_label_will_not_be_added(
        self, scenario: Scenario, *, issue: IssueRef, label: Label
    ) -> None:
        scenario.github.issue(issue).refused_additions.add(label)

    def the_label_will_not_be_removed(
        self, scenario: Scenario, *, issue: IssueRef, label: Label
    ) -> None:
        scenario.github.issue(issue).refused_removals.add(label)

    def slack_will_refuse_the_opener(self, scenario: Scenario) -> None:
        scenario.messages.refuses_next = True

    def the_session_file_will_not_be_written(self, scenario: Scenario) -> None:
        disk = FakeFullDisk(refusing="session.json")
        scenario.mocker.patch.object(Path, "write_text", autospec=True, side_effect=disk.write)

    def the_issue_repo_will_clone_again(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.git.uncloneable.remove(repo_url(issue.repo))

    def github_will_fail_to_list_issues(self, scenario: Scenario, *, repo: RepoName) -> None:
        scenario.github.repos[repo].unavailable = True

    def github_will_list_issues_again(self, scenario: Scenario, *, repo: RepoName) -> None:
        scenario.github.repos[repo].unavailable = False

    def the_escalation_will_ask_again(self, scenario: Scenario, *, issue: IssueRef) -> None:
        scenario.github.issue(issue).add_to_labels(Label.GRILL)


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        suffix = f" {with_answer}" if with_answer else ""
        event = {
            "type": "app_mention",
            "channel": CHANNEL,
            "thread_ts": in_thread,
            "ts": MESSAGE_TS,
            "text": f"<@{BOT_USER_ID}>{suffix}",
            "user": USER_ID,
        }
        context = {"team_id": TEAM_ID}
        on_bot_mentioned(scenario.client, GITHUB_TOKEN, scenario.sessions, event, context)

    def the_bot_polls_for_escalations(
        self, scenario: Scenario, *, repos: list[RepoName], workdir_base: Path
    ) -> None:
        poll_for_escalations(GITHUB_TOKEN, repos, _session_opener(scenario, workdir_base))

    def the_bot_keeps_polling_for_escalations(
        self, scenario: Scenario, *, repos: list[RepoName], workdir_base: Path
    ) -> None:
        keep_polling_for_escalations(GITHUB_TOKEN, repos, _session_opener(scenario, workdir_base))

    def the_default_repos_are_read(self, scenario: Scenario) -> None:
        scenario.default_repos = parse_grill_repos(None)

    def grill_repos_env_is_parsed(self, scenario: Scenario, raw: str | None) -> None:
        try:
            parse_grill_repos(raw)
            scenario.parse_error = None
        except ValueError as exc:
            scenario.parse_error = exc

    def hub_repo_env_is_parsed(self, scenario: Scenario, raw: str | None) -> None:
        try:
            scenario.parsed_hub_url = parse_hub_repo(raw)
            scenario.parse_error = None
        except ValueError as exc:
            scenario.parse_error = exc

    def the_escalation_is_opened(
        self, scenario: Scenario, *, issue: IssueRef, default_channel: str, workdir_base: Path
    ) -> None:
        config = _grill_config(default_channel, workdir_base)
        try:
            open_grilling_session(scenario.client, GITHUB_TOKEN, scenario.sessions, issue, config)
        except (CalledProcessError, TimeoutExpired, GithubException, SlackApiError) as exc:
            scenario.open_error = exc


def _session_opener(scenario: Scenario, workdir_base: Path) -> Callable[[IssueRef], None]:
    config = _grill_config(CHANNEL, workdir_base)
    return lambda issue: open_grilling_session(
        scenario.client, GITHUB_TOKEN, scenario.sessions, issue, config
    )


def _grill_config(default_channel: str, workdir_base: Path) -> GrillConfig:
    return GrillConfig(
        default_channel=ChannelId(default_channel), workdir_base=workdir_base, hub_url=HUB_URL
    )


def _streamed_text(scenario: Scenario) -> str:
    return "".join(
        call.kwargs["markdown_text"] for call in scenario.client.chat_appendStream.call_args_list
    )


def _value_of(command: list[str], flag: str) -> str:
    assert [arg.split("=")[0] for arg in command].count(flag) == 1
    return command[command.index(flag) + 1]


def _assert_headless_turn(command: list[str]) -> None:
    assert command[0] == CLAUDE_PATH
    assert "-p" in command
    assert _value_of(command, "--model") == GRILLING_MODEL
    assert _value_of(command, "--output-format") == "stream-json"
    assert "--verbose" in command
    assert "--allowedTools" in command
    assert "Edit" not in command


def _clone_command(url: CloneUrl, into: Path) -> list[str]:
    return ["git", "clone", "--depth", "1", url, str(into)]


class _Then:
    def exactly_one_opener_opened_a_session(self, scenario: Scenario) -> None:
        assert len(scenario.messages.posted) == 1
        assert len(scenario.sessions) == 1

    def the_first_session_workdir_still_held(
        self, scenario: Scenario, path: str, *, among_sessions: int
    ) -> None:
        assert len(scenario.sessions) == among_sessions
        workdirs = [session.workdir for session in scenario.sessions]
        assert len(set(workdirs)) == among_sessions
        assert (workdirs[0] / path).is_file()
        assert (workdirs[0] / "session.json").is_file()

    def the_failures_logged_were(self, scenario: Scenario, *reasons: str) -> None:
        logged = [str(record.exc_info[1]) for record in scenario.logs.records if record.exc_info]
        assert len(logged) == len(reasons)
        for reason, error in zip(reasons, logged, strict=True):
            assert reason in error

    def the_grilling_sessions_opened_were(
        self, scenario: Scenario, *, for_issues: list[IssueRef]
    ) -> None:
        assert [session.issue for session in scenario.sessions] == for_issues
        assert len(scenario.messages.posted) == len(for_issues)
        for issue in for_issues:
            assert scenario.github.issue(issue).label_names() == [Label.ACTIVE]

    def the_failures_logged_said(self, scenario: Scenario, *messages: str) -> None:
        logged = [record.getMessage() for record in scenario.logs.records if record.exc_info]
        assert logged == list(messages)

    def the_bot_logged_opening(self, scenario: Scenario, *, for_issues: list[IssueRef]) -> None:
        logged = [
            record.getMessage()
            for record in scenario.logs.records
            if record.levelno == logging.INFO and record.name.startswith("grill_bot")
        ]
        assert logged == [f"opening grilling session for {issue.label}" for issue in for_issues]

    def the_turn_failure_logged(self, scenario: Scenario, error: str, *, in_thread: str) -> None:
        [record] = [record for record in scenario.logs.records if record.exc_info]
        assert record.getMessage() == f"grilling turn failed for {in_thread}"
        assert record.exc_info is not None
        assert str(record.exc_info[1]) == error

    def claude_failed_saying(self, scenario: Scenario, stderr: str) -> None:
        [record] = [record for record in scenario.logs.records if record.exc_info]
        assert record.exc_info is not None
        failure = record.exc_info[1]
        assert isinstance(failure, CalledProcessError)
        assert failure.returncode == 1
        assert failure.cmd == scenario.claude.turns[-1].args
        assert failure.stderr == stderr

    def the_bot_reacted(self, scenario: Scenario, *reactions: Reaction) -> None:
        assert scenario.reactions.reactions_for(CHANNEL, MESSAGE_TS) == set(reactions)

    def claude_was_asked_ending_with(self, scenario: Scenario, text: str) -> None:
        assert scenario.claude.turns[-1].prompt.endswith(text)

    def claude_was_killed(self, scenario: Scenario, *, killed: bool = True) -> None:
        assert [turn.killed for turn in scenario.claude.turns] == [killed]

    def nothing_is_still_cloning(self, scenario: Scenario) -> None:
        assert not scenario.git.still_running

    def git_failed_saying(self, scenario: Scenario, stderr: str) -> None:
        failure = scenario.open_error
        assert isinstance(failure, CalledProcessError)
        assert (failure.stdout, failure.stderr) == ("", stderr)

    def opening_failed_with(self, scenario: Scenario, reason: str) -> None:
        assert reason in str(scenario.open_error)

    def the_bot_answered(
        self,
        scenario: Scenario,
        reply: str,
        *,
        in_thread: str,
        with_session_id: str,
        with_answer: str,
    ) -> None:
        scenario.client.chat_startStream.assert_called_once_with(
            channel=CHANNEL,
            thread_ts=in_thread,
            recipient_user_id=USER_ID,
            recipient_team_id=TEAM_ID,
        )
        assert reply in _streamed_text(scenario)
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        [turn] = scenario.claude.turns
        assert turn.args[-2:] == ["--resume", with_session_id]
        _assert_headless_turn(turn.args)
        assert turn.prompt == with_answer
        assert turn.cwd == scenario.workdir_base / in_thread
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        assert scenario.reactions.reactions_for(CHANNEL, MESSAGE_TS) == {Reaction.DONE}

    def the_bot_streamed(self, scenario: Scenario, reply: str) -> None:
        assert _streamed_text(scenario) == f"{reply}\n\n"

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=TURN_FAILED_MESSAGE, thread_ts=in_thread
        )
        assert len(scenario.claude.turns) == 1
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        assert scenario.reactions.reactions_for(CHANNEL, MESSAGE_TS) == {Reaction.FAILED}

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=OUT_OF_SESSION_MESSAGE, thread_ts=in_thread
        )
        assert scenario.claude.turns == []

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=NUDGE_MESSAGE, thread_ts=in_thread
        )
        assert scenario.claude.turns == []

    def the_default_polled_repos_are(self, scenario: Scenario, *, repos: list[RepoName]) -> None:
        assert scenario.default_repos == repos

    def the_default_hub_url_is(self, scenario: Scenario, *, url: CloneUrl) -> None:
        assert scenario.parsed_hub_url == url

    def startup_was_rejected_naming(self, scenario: Scenario, variable: str) -> None:
        assert scenario.parse_error is not None
        assert variable in str(scenario.parse_error)

    def startup_was_rejected_saying(self, scenario: Scenario, message: str) -> None:
        assert str(scenario.parse_error) == message

    def the_grilling_started(
        self, scenario: Scenario, reply: str, *, in_thread: str, with_session_id: str
    ) -> None:
        scenario.client.chat_startStream.assert_called_once_with(
            channel=CHANNEL,
            thread_ts=in_thread,
            recipient_user_id=USER_ID,
            recipient_team_id=TEAM_ID,
        )
        assert reply in _streamed_text(scenario)
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        [turn] = scenario.claude.turns
        assert "--resume" not in turn.args
        _assert_headless_turn(turn.args)
        assert turn.prompt.startswith(
            "Use the /grilling skill to grill this GitHub issue into a spec.\n\n"
        )
        assert turn.prompt.endswith("\n\n# Test issue\n\nTest body")
        assert turn.cwd == scenario.sessions[0].workdir
        started = scenario.sessions[0]
        assert started.claude_session is not None
        assert started.claude_session.id == with_session_id
        assert scenario.reactions.reactions_for(CHANNEL, MESSAGE_TS) == {Reaction.DONE}

    def the_grilling_session_was_opened(
        self, scenario: Scenario, *, in_channel: str, for_issue: IssueRef, in_workdir_named: str
    ) -> None:
        posts = scenario.client.chat_postMessage.call_args_list
        assert posts[0].kwargs["channel"] == in_channel
        assert posts[0].kwargs["thread_ts"] is None
        assert "Mention me here to start" in posts[0].kwargs["text"]
        number = for_issue.number
        link = f"<https://github.com/{for_issue.repo}/issues/{number}|{for_issue.repo}#{number}>"
        assert link in posts[0].kwargs["text"]
        assert scenario.claude.turns == []
        scenario.client.chat_startStream.assert_not_called()
        assert len(scenario.sessions) == 1
        opened = scenario.sessions[0]
        assert opened.issue == for_issue
        assert opened.workdir.parent == scenario.workdir_base
        assert re.fullmatch(rf"{re.escape(in_workdir_named)}-\w+", opened.workdir.name)
        assert opened.slack_thread.channel == in_channel
        assert opened.claude_session is None
        meta = json.loads((opened.workdir / "session.json").read_text())
        assert meta["issue"]["number"] == for_issue.number
        assert meta["claude_session"]["id"] is None
        assert meta["slack_thread"]["thread_ts"] == OPENER_TS
        assert (opened.workdir / ".claude" / "skills" / "grilling").exists()
        assert [path.name for path in (opened.workdir / ".claude").iterdir()] == ["skills"]
        names = sorted(path.name for path in opened.workdir.iterdir())
        assert names == [".claude", "repo", "session.json"]
        assert [call.args[0] for call in scenario.git_popen.call_args_list] == [
            _clone_command(HUB_URL, opened.workdir / "hub"),
            _clone_command(repo_url(for_issue.repo), opened.workdir / "repo"),
        ]
        assert scenario.github.issue(for_issue).label_names() == [Label.ACTIVE]

    def the_grilling_session_was_not_opened(
        self,
        scenario: Scenario,
        *,
        for_issue: IssueRef,
        labelled: tuple[Label, ...] = (Label.GRILL,),
    ) -> None:
        assert scenario.open_error is not None
        assert scenario.sessions == []
        assert scenario.messages.posted == []
        assert list(scenario.workdir_base.iterdir()) == []
        assert scenario.github.issue(for_issue).label_names() == list(labelled)


given = _Given()
when = _When()
then = _Then()
