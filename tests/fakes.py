import errno
import math
import shutil
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from io import BytesIO, StringIO
from itertools import count
from pathlib import Path
from signal import SIGKILL
from subprocess import PIPE, TimeoutExpired
from typing import IO, Self

from github import BadCredentialsException, GithubException, UnknownObjectException
from github.Auth import Token
from requests.exceptions import RetryError
from slack_sdk.errors import SlackApiError

from grill_bot.models.git import CloneUrl
from grill_bot.models.github import IssueRef
from tests.claude_stream import SESSION_ID

_ISSUE_STATES = ("open", "closed", "all")


def repo_url(repo: str) -> CloneUrl:
    return CloneUrl(f"https://github.com/{repo}.git")


def _not_found() -> UnknownObjectException:
    return UnknownObjectException(404, {"message": "Not Found"})


def _forbidden() -> GithubException:
    return GithubException(403, {"message": "Resource not accessible by personal access token"})


def _slack_error(code: str) -> SlackApiError:
    return SlackApiError(code, {"ok": False, "error": code})  # type: ignore[no-untyped-call]


@dataclass(frozen=True)
class FakeLabel:
    name: str


@dataclass
class FakeIssue:
    number: int
    title: str
    body: str | None
    state: str
    labels: list[FakeLabel]
    refused_additions: set[str] = field(default_factory=set)
    refused_removals: set[str] = field(default_factory=set)
    refuses_edits: bool = False

    def label_names(self) -> list[str]:
        return [label.name for label in self.labels]

    def remove_from_labels(self, name: str) -> None:
        if name in self.refused_removals:
            raise _forbidden()
        if name not in self.label_names():
            raise _not_found()
        self.labels = [label for label in self.labels if label.name != name]

    def add_to_labels(self, name: str) -> None:
        if name in self.refused_additions:
            raise _forbidden()
        if name not in self.label_names():
            self.labels.append(FakeLabel(name))

    def edit(self, *, body: str) -> None:
        if self.refuses_edits:
            raise _forbidden()
        self.body = body


@dataclass
class FakeRepo:
    issues: dict[int, FakeIssue] = field(default_factory=dict)
    unavailable: bool = False

    def get_issue(self, number: int) -> FakeIssue:
        if number not in self.issues:
            raise _not_found()
        return self.issues[number]

    def get_issues(self, state: str = "open") -> list[FakeIssue]:
        if self.unavailable:
            raise RetryError("Max retries exceeded: too many 502 error responses")
        if state not in _ISSUE_STATES:
            raise GithubException(422, {"message": "Validation Failed"})
        newest_first = sorted(self.issues.values(), key=lambda issue: issue.number, reverse=True)
        return [issue for issue in newest_first if state in ("all", issue.state)]


class FakeGitHub:
    def __init__(self, token: str) -> None:
        self.repos: dict[str, FakeRepo] = {}
        self._token = token

    def connect(self, *, auth: Token | None = None) -> Self:
        if auth is None or auth.token != self._token:
            raise BadCredentialsException(401, {"message": "Bad credentials"})
        return self

    def close(self) -> None:
        pass

    def get_repo(self, name: str) -> FakeRepo:
        if name not in self.repos:
            raise _not_found()
        return self.repos[name]

    def add_repo(self, name: str) -> FakeRepo:
        return self.repos.setdefault(name, FakeRepo())

    def add_issue(
        self,
        ref: IssueRef,
        *,
        label: str,
        title: str = "Test issue",
        body: str = "Test body",
        state: str = "open",
    ) -> None:
        issue = FakeIssue(ref.number, title, body, state, [FakeLabel(label)])
        self.add_repo(ref.repo).issues[ref.number] = issue

    def issue(self, ref: IssueRef) -> FakeIssue:
        return self.get_repo(ref.repo).get_issue(ref.number)


class FakeGitProcess:
    def __init__(
        self, git: "FakeGit", cmd: list[str], pid: int, *, pipes: tuple[bool, bool], text: bool
    ) -> None:
        self.args = cmd
        self.pid = pid
        self.returncode = 0
        self._git = git
        self._pipes = pipes
        self._text = text

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        pass

    def communicate(self, timeout: float | None = None) -> tuple[str | bytes | None, ...]:
        self.returncode, error = self._git.transfer(self, timeout)
        return tuple(
            (text if self._text else text.encode()) if piped else None
            for piped, text in zip(self._pipes, ("", error), strict=True)
        )


class FakeGit:
    def __init__(self, github: FakeGitHub, hub_url: CloneUrl) -> None:
        self.github = github
        self.hub_url = hub_url
        self.uncloneable: set[CloneUrl] = set()
        self.clone_seconds: dict[CloneUrl, int] = {}
        self.still_running: set[int] = set()
        self._group_leaders: set[int] = set()
        self._pids = count(1000)

    def popen(
        self,
        cmd: list[str],
        *,
        stdout: int | None = None,
        stderr: int | None = None,
        text: bool | None = None,
        start_new_session: bool = False,
    ) -> FakeGitProcess:
        pipes = (stdout == PIPE, stderr == PIPE)
        process = FakeGitProcess(self, cmd, next(self._pids), pipes=pipes, text=bool(text))
        self.still_running.add(process.pid)
        if start_new_session:
            self._group_leaders.add(process.pid)
        return process

    def killpg(self, pgid: int, sig: int) -> None:
        if pgid not in self._group_leaders:
            raise ProcessLookupError(errno.ESRCH, "No such process")
        if sig == SIGKILL:
            self.still_running.discard(pgid)

    def transfer(self, process: FakeGitProcess, timeout: float | None) -> tuple[int, str]:
        cmd = process.args
        if timeout is not None and self.clone_seconds.get(CloneUrl(cmd[-2]), 0) > timeout:
            (Path(cmd[-1]) / ".git").mkdir(parents=True)
            raise TimeoutExpired(cmd, timeout)
        self.still_running.discard(process.pid)
        return self._execute(cmd)

    def _execute(self, cmd: list[str]) -> tuple[int, str]:
        match cmd:
            case ["git", "clone", url, into]:
                return self._clone(url, Path(into))
            case ["git", "clone", "--depth", depth, url, into]:
                if not depth.isdecimal() or int(depth) == 0:
                    return 128, f"fatal: depth {depth} is not a positive number"
                return self._clone(url, Path(into))
            case ["git", *_]:
                raise NotImplementedError(f"FakeGit does not model: {' '.join(cmd)}")
        raise FileNotFoundError(cmd[0])

    def _clone(self, url: str, into: Path) -> tuple[int, str]:
        hosted = {repo_url(name) for name in self.github.repos}
        if url not in hosted | {self.hub_url} or url in self.uncloneable:
            return 128, f"fatal: repository '{url}' not found"
        if into.exists() and any(into.iterdir()):
            return 128, f"fatal: destination path '{into}' already exists"
        (into / ".git").mkdir(parents=True)
        (into / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        if url == self.hub_url:
            skill = into / ".claude" / "skills" / "grilling" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("# grilling")
        return 0, ""


class FakeMessages:
    def __init__(self, first_ts: str) -> None:
        self.first_ts = first_ts
        self.posted: list[str] = []
        self.refuses_next = False

    def post(self, *, channel: str, text: str, thread_ts: str | None = None) -> dict[str, str]:
        if self.refuses_next:
            self.refuses_next = False
            raise _slack_error("channel_not_found")
        ts = f"{self.first_ts}.{len(self.posted)}" if self.posted else self.first_ts
        self.posted.append(text)
        return {"ts": ts}


class FakeFullDisk:
    def __init__(self, refusing: str) -> None:
        self.refusing = refusing
        self.write_text = Path.write_text

    def write(self, path: Path, data: str) -> int:
        if path.name == self.refusing:
            self.write_text(path, "")
            raise OSError(errno.ENOSPC, "No space left on device")
        return self.write_text(path, data)


class FakeBusyDisk:
    def __init__(self, refusing: str) -> None:
        self.refusing = refusing
        self.rmtree = shutil.rmtree

    def remove(self, path: Path, ignore_errors: bool = False) -> None:
        if path.name != self.refusing:
            self.rmtree(path, ignore_errors=ignore_errors)
            return
        for child in path.iterdir():
            if child.is_dir():
                self.rmtree(child)
            else:
                child.unlink()
        if not ignore_errors:
            raise OSError(errno.EBUSY, "Device or resource busy", str(path))


class FakeReactions:
    def __init__(self) -> None:
        self._by_message: dict[tuple[str, str], set[str]] = {}
        self.refuses_removals = False

    def reactions_for(self, channel: str, timestamp: str) -> set[str]:
        return self._by_message.setdefault((channel, timestamp), set())

    def add(self, *, channel: str, timestamp: str, name: str) -> None:
        reactions = self.reactions_for(channel, timestamp)
        if name in reactions:
            raise _slack_error("already_reacted")
        reactions.add(name)

    def remove(self, *, channel: str, timestamp: str, name: str) -> None:
        if self.refuses_removals:
            raise _slack_error("ratelimited")
        reactions = self.reactions_for(channel, timestamp)
        if name not in reactions:
            raise _slack_error("no_reaction")
        reactions.remove(name)


class FakeStreams:
    def __init__(self, ts: str) -> None:
        self._first_ts = ts
        self._started = 0
        self._open: set[tuple[str, str]] = set()

    def start(self, *, channel: str, **_kwargs: object) -> dict[str, str]:
        ts = f"{self._first_ts}.{self._started}" if self._started else self._first_ts
        self._started += 1
        self._open.add((channel, ts))
        return {"ts": ts}

    def append(self, *, channel: str, ts: str, **_kwargs: object) -> None:
        self._require_open(channel, ts)

    def stop(self, *, channel: str, ts: str) -> None:
        self._require_open(channel, ts)
        self._open.remove((channel, ts))

    def _require_open(self, channel: str, ts: str) -> None:
        if (channel, ts) not in self._open:
            raise _slack_error("message_not_in_streaming_state")


class _ClaudeInput:
    def __init__(self, text: bool) -> None:
        self._text = text
        self.written: list[str] = []
        self.closed = False

    def write(self, data: str | bytes) -> int:
        if self.closed:
            raise ValueError("I/O operation on closed file.")
        if isinstance(data, str) != self._text:
            raise TypeError(f"write() argument must be {'str' if self._text else 'bytes'}")
        self.written.append(data if isinstance(data, str) else data.decode())
        return len(data)

    def close(self) -> None:
        self.closed = True


class FakeClaudeProcess:
    def __init__(
        self,
        claude: "FakeClaude",
        args: list[str],
        cwd: Path | None,
        *,
        pipes: tuple[bool, bool, bool],
        text: bool,
    ) -> None:
        self.args = args
        self.cwd = cwd
        self.killed = False
        self._exited = False
        self.seconds: float = claude.seconds
        self._claude = claude
        self._exit_code = claude.exit_code
        self._lines = claude.stdout
        self._text = text
        self.stdin = _ClaudeInput(text) if pipes[0] else None
        self.stdout = self._output() if pipes[1] else None
        errors = claude.stderr
        self.stderr: IO[str] | IO[bytes] | None = (
            (StringIO(errors) if text else BytesIO(errors.encode())) if pipes[2] else None
        )

    @property
    def prompt(self) -> str:
        assert self.stdin is not None
        return "".join(self.stdin.written)

    def refuse(self, error: str) -> None:
        self._exit_code = 1
        self._lines = []
        if self.stderr is not None:
            self.stderr = StringIO(error) if self._text else BytesIO(error.encode())

    def kill(self) -> None:
        if not self._exited:
            self.killed = True

    def wait(self) -> int:
        self._exited = True
        return -9 if self.killed else self._exit_code

    def _output(self) -> Iterator[str | bytes]:
        if self.stdin is not None and not self.stdin.closed:
            self.seconds = math.inf
        for timer in self._claude.timers:
            if timer.is_due(self.seconds):
                timer.fire()
        if self.killed:
            return
        for line in self._lines:
            yield f"{line}\n" if self._text else f"{line}\n".encode()


class FakeTimer:
    def __init__(self, interval: float, function: Callable[[], None]) -> None:
        self.interval = interval
        self.function = function

        self._started = False
        self._cancelled = False

    def start(self) -> None:
        if self._started:
            raise RuntimeError("threads can only be started once")
        self._started = True

    def cancel(self) -> None:
        self._cancelled = True

    def is_due(self, seconds: float) -> bool:
        live = self._started and not self._cancelled
        return live and self.interval is not None and seconds > self.interval

    def fire(self) -> None:
        if callable(self.function):
            self.function()


class FakeClaude:
    def __init__(self, path: str) -> None:
        self.path = path
        self.installed = True
        self.stdout: Iterable[str] = []
        self.stderr = ""
        self.exit_code = 0
        self.seconds = 0
        self.turns: list[FakeClaudeProcess] = []
        self.conversations: set[str] = set()
        self.timers: list[FakeTimer] = []

    def which(self, name: str) -> str | None:
        return self.path if self.installed and name == "claude" else None

    def popen(
        self,
        args: list[str],
        *,
        stdin: int | None = None,
        stdout: int | None = None,
        stderr: int | None = None,
        text: bool | None = None,
        cwd: Path | None = None,
    ) -> FakeClaudeProcess:
        if cwd is not None and not cwd.is_dir():
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", str(cwd))
        if args[0] != self.path:
            raise FileNotFoundError(errno.ENOENT, "No such file or directory", args[0])
        pipes = (stdin == PIPE, stdout == PIPE, stderr == PIPE)
        process = FakeClaudeProcess(self, args, cwd, pipes=pipes, text=bool(text))
        self.turns.append(process)
        if "--resume" not in args:
            self.conversations.add(SESSION_ID)
        elif (resumed := args[args.index("--resume") + 1]) not in self.conversations:
            process.refuse(f"No conversation found with session ID: {resumed}")
        return process

    def timer(self, interval: float, function: Callable[[], None]) -> FakeTimer:
        timer = FakeTimer(interval, function)
        self.timers.append(timer)
        return timer
