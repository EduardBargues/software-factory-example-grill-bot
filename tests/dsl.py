"""Given / When / Then test DSL. A Scenario hides the mocks so tests speak only GLOSSARY terms.

Tests describe domain scenarios — what the bot does — not adapter mechanics or internal helpers.
We mock only the EXTERNAL DEPENDENCIES our code calls (the Slack `WebClient`, the claude CLI
subprocess, the PyGithub client); the adapters themselves run for real, so they are covered
*indirectly* by these scenarios. Never mock our own adapter functions, and never write a dedicated
adapter test. Tense by role: given → future, when → present, then → past. Assert only through
`then` — never a bare `assert` in a test; every check is a `then.*` step, so failures read in
domain terms (enforced by `scripts/check_test_conventions.py`).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from pytest_mock import MockerFixture, MockType

from grill_bot.config import GrillConfig
from grill_bot.models.claude import ClaudeSession, SessionId
from grill_bot.models.domain import GrillingSession
from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueNumber, IssueRef, Label, RepoName
from grill_bot.models.slack import (
    ChannelId,
    Mention,
    MessageTs,
    Reaction,
    SlackThread,
    TeamId,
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
from grill_bot.use_cases.poll_for_escalations import find_escalations

BOT_USER_ID = "UBOT123"
CHANNEL = "C_TEST"
MESSAGE_TS = "msg.001"  # the human's @mention message (what the bot reacts to)
SESSION_ID = "sess-test-abc"
GITHUB_TOKEN = "ghp-test"
OPENER_TS = "opener.ts.001"  # ts of the opener invite the bot posts; replies thread off it
STREAM_TS = "stream.ts.001"  # ts of the live streaming message the turn's blocks are appended to
USER_ID = "U_HUMAN"  # the human who mentions the bot — the stream's recipient
TEAM_ID = "T_WORKSPACE"  # that human's workspace — chat.startStream needs it for channel streams
_WORKDIR = Path("/tmp/grill-test")  # turn-test sessions never touch the fs via workdir
HUB_URL = CloneUrl("https://github.com/owner/hub.git")  # mocked; the fake clone lays down skills


@dataclass(frozen=True)
class _FakeLabel:
    name: str


@dataclass(frozen=True)
class _FakeIssue:
    number: int
    labels: list[_FakeLabel]


@dataclass(frozen=True)
class _FakeRepo:
    issues: list[_FakeIssue]

    def get_issues(self, **_kwargs: object) -> list[_FakeIssue]:
        return self.issues


def _fake_git_clone(cmd: list[str], **_kwargs: object) -> None:
    """Stands in for `git clone`: lays down a minimal tree so copy_tree has real files to copy."""
    into = Path(cmd[-1])
    if into.name == "hub":
        skills = into / ".claude" / "skills" / "grilling"
        skills.mkdir(parents=True)
        (skills / "SKILL.md").write_text("# grilling")
    else:
        into.mkdir(parents=True, exist_ok=True)


def _stream_lines(reply: str) -> list[str]:
    """Fake `claude -p --output-format stream-json` stdout lines (what the adapter iterates over).

    Mirrors a real turn: an init event, a blank line, an assistant message carrying a tool-use
    block alongside the text (the skill dispatches a sub-agent), then the final result event.
    """
    return [
        json.dumps({"type": "system", "subtype": "init", "session_id": SESSION_ID}),
        "",
        json.dumps(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "tool_use", "name": "Task", "input": {}},
                        {"type": "text", "text": reply},
                    ]
                },
            }
        ),
        json.dumps(
            {"type": "result", "subtype": "success", "session_id": SESSION_ID, "result": reply}
        ),
    ]


class Scenario:
    """Holds a test's mocks and state; only the DSL touches them, never a test body.

    Mocks the external dependencies — never our adapters:
      - `client`      : the Slack `WebClient` the slack adapter calls.
      - `claude_popen`: the subprocess the claude adapter streams stdout from.
      - `github`      : the PyGithub client the github adapter constructs.
    """

    def __init__(self, mocker: MockerFixture) -> None:
        self.client: MockType = mocker.MagicMock()
        self.sessions: list[GrillingSession] = []
        self.detected: list[IssueRef] = []
        self.original_ref: IssueRef | None = None  # the ref a round-trip scenario starts from
        self.url_to_parse: str = ""  # the URL under test, fed to IssueRef.from_url
        self.parsed_ref: IssueRef | None = None  # what from_url returned
        # Claude: streamed via Popen — mock it; the adapter iterates proc.stdout line by line.
        mocker.patch("grill_bot.adapters.claude.shutil.which", return_value="/usr/bin/claude")
        self.claude_popen: MockType = mocker.patch("grill_bot.adapters.claude.subprocess.Popen")
        self.claude_proc: MockType = self.claude_popen.return_value
        self.claude_proc.stdin = mocker.MagicMock()
        self.claude_proc.stderr = mocker.MagicMock()
        self.claude_proc.stdout = _stream_lines("")
        self.claude_proc.wait.return_value = 0
        # Slack streaming: the opener/turn stream blocks into the thread; startStream returns a ts.
        self.client.chat_startStream.return_value = {"ts": STREAM_TS}
        # GitHub: the adapter constructs a PyGithub client — mock the class; the adapter runs.
        self.github: MockType = mocker.patch("grill_bot.adapters.github.Github")
        self.github.return_value.get_repo.return_value.get_issues.return_value = []
        # The single issue the opener/kickoff fetches and relabels (set by `an_escalation_to_open`).
        self.grilled_issue: MockType = mocker.MagicMock()
        self.grilled_issue.title = "Test issue"
        self.grilled_issue.body = "Test body"
        self.github.return_value.get_repo.return_value.get_issue.return_value = self.grilled_issue
        # post_message returns the posted message's ts; the opener uses the first as the thread id.
        self.client.chat_postMessage.return_value = {"ts": OPENER_TS}
        # Git: the adapter shells out to `git` — mock the subprocess; the fake lays down files.
        self.git_run: MockType = mocker.patch("grill_bot.adapters.git.run")
        self.git_run.side_effect = _fake_git_clone


class _Given:
    def an_active_grilling_session(
        self,
        scenario: Scenario,
        *,
        in_thread: str,
        issue: IssueRef,
        session_id: str = SESSION_ID,
    ) -> None:
        """A session whose grilling has already started — the next mention resumes it."""
        scenario.sessions.append(
            GrillingSession(
                slack_thread=SlackThread(channel=ChannelId(CHANNEL), thread_ts=ThreadTs(in_thread)),
                issue=issue,
                claude_session=ClaudeSession(id=SessionId(session_id)),
                workdir=_WORKDIR / in_thread,
            )
        )

    def a_pending_grilling_session(
        self, scenario: Scenario, *, in_thread: str, issue: IssueRef
    ) -> None:
        """A session the opener registered but no one has mentioned yet — a mention starts it."""
        scenario.sessions.append(
            GrillingSession(
                slack_thread=SlackThread(channel=ChannelId(CHANNEL), thread_ts=ThreadTs(in_thread)),
                issue=issue,
                claude_session=None,
                workdir=_WORKDIR / in_thread,
            )
        )

    def claude_will_reply(self, scenario: Scenario, reply: str) -> None:
        scenario.claude_proc.stdout = _stream_lines(reply)

    def claude_will_fail(self, scenario: Scenario) -> None:
        scenario.claude_proc.wait.return_value = 1  # non-zero exit → the adapter raises

    def issues_await_grilling(self, scenario: Scenario, *, by_repo: dict[str, list[int]]) -> None:
        def _get_repo(name: str) -> _FakeRepo:
            return _FakeRepo(
                issues=[
                    _FakeIssue(number=number, labels=[_FakeLabel(Label.GRILL)])
                    for number in by_repo.get(name, [])
                ]
            )

        scenario.github.return_value.get_repo.side_effect = _get_repo

    def an_escalation_to_open(self, scenario: Scenario, *, titled: str, body: str) -> None:
        scenario.grilled_issue.title = titled
        scenario.grilled_issue.body = body

    def an_issue_ref(self, scenario: Scenario, *, repo: str, number: int) -> None:
        """An IssueRef whose own web URL is the URL the scenario will parse back (a round-trip)."""
        scenario.original_ref = IssueRef(repo=RepoName(repo), number=IssueNumber(number))
        scenario.url_to_parse = scenario.original_ref.url

    def a_url(self, scenario: Scenario, *, url: str) -> None:
        """An arbitrary URL or string to parse — not necessarily an issue URL."""
        scenario.url_to_parse = url


class _When:
    def the_bot_is_mentioned(self, scenario: Scenario, *, in_thread: str, with_answer: str) -> None:
        suffix = f" {with_answer}" if with_answer else ""
        mention = Mention(
            channel=ChannelId(CHANNEL),
            thread_ts=ThreadTs(in_thread),
            message_ts=MessageTs(MESSAGE_TS),
            text=f"<@{BOT_USER_ID}>{suffix}",
            user=UserId(USER_ID),
            team=TeamId(TEAM_ID),
        )
        on_bot_mentioned(scenario.client, GITHUB_TOKEN, scenario.sessions, mention)

    def the_repos_are_polled(self, scenario: Scenario, *, repos: list[str]) -> None:
        scenario.detected = find_escalations(GITHUB_TOKEN, repos)

    def the_url_is_parsed(self, scenario: Scenario) -> None:
        scenario.parsed_ref = IssueRef.from_url(scenario.url_to_parse)

    def the_escalation_is_opened(
        self, scenario: Scenario, *, issue: IssueRef, default_channel: str, workdir_base: Path
    ) -> None:
        config = GrillConfig(
            default_channel=ChannelId(default_channel), workdir_base=workdir_base, hub_url=HUB_URL
        )
        open_grilling_session(scenario.client, GITHUB_TOKEN, scenario.sessions, issue, config)


def _streamed_text(scenario: Scenario) -> str:
    """All the text the turn appended to the live stream, joined — what the human saw unfold."""
    return "".join(
        call.kwargs["markdown_text"] for call in scenario.client.chat_appendStream.call_args_list
    )


class _Then:
    def the_bot_answered(
        self,
        scenario: Scenario,
        reply: str,
        *,
        in_thread: str,
        with_session_id: str,
        with_answer: str,
    ) -> None:
        # The reply is streamed live to the mentioner, not posted as one final message.
        scenario.client.chat_startStream.assert_called_once_with(
            channel=CHANNEL,
            thread_ts=in_thread,
            recipient_user_id=USER_ID,
            recipient_team_id=TEAM_ID,
        )
        assert reply in _streamed_text(scenario)
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        scenario.claude_popen.assert_called_once()
        command = scenario.claude_popen.call_args.args[0]
        assert "--resume" in command
        assert with_session_id in command
        scenario.claude_proc.stdin.write.assert_called_once_with(with_answer)
        assert "--allowedTools" in command
        assert "Edit" not in command
        assert scenario.claude_popen.call_args.kwargs["cwd"] == _WORKDIR / in_thread
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.DONE
        )

    def the_bot_reported_a_failure(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=TURN_FAILED_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_popen.assert_called_once()
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.WORKING
        )
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.FAILED
        )

    def the_bot_said_the_mention_was_not_in_an_active_grilling_session(
        self, scenario: Scenario, *, in_thread: str
    ) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=OUT_OF_SESSION_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_popen.assert_not_called()

    def the_bot_nudged_the_empty_mention(self, scenario: Scenario, *, in_thread: str) -> None:
        scenario.client.chat_postMessage.assert_called_once_with(
            channel=CHANNEL, text=NUDGE_MESSAGE, thread_ts=in_thread
        )
        scenario.claude_popen.assert_not_called()

    def the_escalations_detected_were(
        self, scenario: Scenario, *, expected: list[IssueRef]
    ) -> None:
        assert scenario.detected == expected

    def the_original_ref_was_recovered(self, scenario: Scenario) -> None:
        """The parse round-tripped: from_url(ref.url) gave back the very same IssueRef."""
        assert scenario.parsed_ref == scenario.original_ref

    def no_issue_ref_was_parsed(self, scenario: Scenario) -> None:
        assert scenario.parsed_ref is None

    def the_parsed_ref_was(self, scenario: Scenario, *, repo: str, number: int) -> None:
        expected = IssueRef(repo=RepoName(repo), number=IssueNumber(number))
        assert scenario.parsed_ref == expected

    def the_grilling_started(
        self, scenario: Scenario, reply: str, *, in_thread: str, with_session_id: str
    ) -> None:
        """The first mention started (not resumed) the grilling, streaming live to the mentioner."""
        scenario.client.chat_startStream.assert_called_once_with(
            channel=CHANNEL,
            thread_ts=in_thread,
            recipient_user_id=USER_ID,
            recipient_team_id=TEAM_ID,
        )
        assert reply in _streamed_text(scenario)
        scenario.client.chat_stopStream.assert_called_once_with(channel=CHANNEL, ts=STREAM_TS)
        scenario.claude_popen.assert_called_once()
        command = scenario.claude_popen.call_args.args[0]
        assert "--resume" not in command  # a fresh session, not a resume
        assert "--allowedTools" in command
        assert "Edit" not in command
        assert "/grilling" in scenario.claude_proc.stdin.write.call_args.args[0]
        started = scenario.sessions[0]
        assert started.claude_session is not None  # pending no longer: the kickoff recorded the id
        assert started.claude_session.id == with_session_id
        scenario.client.reactions_add.assert_any_call(
            channel=CHANNEL, timestamp=MESSAGE_TS, name=Reaction.DONE
        )

    def the_grilling_session_was_opened(
        self, scenario: Scenario, *, in_channel: str, for_issue: IssueRef
    ) -> None:
        posts = scenario.client.chat_postMessage.call_args_list
        assert posts[0].kwargs["channel"] == in_channel  # opener posted to the requested channel
        assert posts[0].kwargs["thread_ts"] is None  # the opener opens the thread, not a reply
        assert "Mention me here to start" in posts[0].kwargs["text"]  # it invites a human to begin
        # The opener only invites + prepares: no Claude turn and no stream until the first mention.
        scenario.claude_popen.assert_not_called()
        scenario.client.chat_startStream.assert_not_called()
        assert len(scenario.sessions) == 1
        opened = scenario.sessions[0]
        assert opened.issue == for_issue
        assert opened.slack_thread.channel == in_channel
        assert opened.claude_session is None  # pending until the first mention kicks it off
        meta = json.loads((opened.workdir / "session.json").read_text())
        assert meta["issue"]["number"] == for_issue.number
        assert meta["claude_session"]["id"] is None
        assert meta["slack_thread"]["thread_ts"] == OPENER_TS
        assert (opened.workdir / ".claude" / "skills" / "grilling").exists()
        assert not (opened.workdir / "hub").exists()  # hub clone deleted after skills copied
        assert (opened.workdir / "repo").exists()
        scenario.grilled_issue.remove_from_labels.assert_called_once_with(Label.GRILL)
        scenario.grilled_issue.add_to_labels.assert_called_once_with(Label.ACTIVE)


given = _Given()
when = _When()
then = _Then()
