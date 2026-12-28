"""Use case — what the bot does when it is mentioned in a Slack thread.

The orchestration layer: it holds the grilling logic and calls the pure adapter functions. The
first mention in a session's thread *starts* the Claude session (seeded with the issue); later
mentions *resume* it with the human's answer. Either way the turn streams live into the thread,
addressed to the human who mentioned the bot, so the questions land as Claude asks them (#46).
"""

import logging
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from slack_sdk import WebClient

from grill_bot import one_way_doors
from grill_bot.adapters import claude, file_system, github, slack
from grill_bot.models.claude import EmptyAnswerError, GrillingAnswer
from grill_bot.models.domain import REPO_CLONE_DIR, GrillingSession, ProposedDesign
from grill_bot.models.github import (
    CodeRef,
    Issue,
    IssueRef,
    PullRequestRef,
    Reference,
    ReferenceTarget,
    RepoPath,
    WrittenPath,
)
from grill_bot.models.slack import (
    ChannelId,
    LinkUrl,
    MarkdownKind,
    MarkdownPart,
    MarkdownText,
    Mention,
    MessageTs,
    Reaction,
    StreamHandle,
    ThreadTs,
)

logger = logging.getLogger(__name__)

OUT_OF_SESSION_MESSAGE = (
    "Hi! I only help inside an active grilling session, and this thread isn't one yet. "
    "A session starts from a `needs-a-human` issue — mention me there once it's running."
)
NUDGE_MESSAGE = (
    "Looks like that message was just my name. Mention me again with your answer "
    "and I'll pick it up."
)
NOT_AN_APPROVER_MESSAGE = (
    "Only an approver can approve a one-way door, so I recorded nothing. The design is still open: "
    "an approver can answer `yes`. `GRILL_APPROVERS` lists who they are."
)
TURN_FAILED_MESSAGE = "Sorry — I hit an error running that turn. Mention me again to retry."


def on_bot_mentioned(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    event: Mapping[str, object],
    context: Mapping[str, object],
) -> None:
    """Starts or resumes the mentioned thread's grilling; replies inline if there's no session.

    The first mention in a session starts the grilling (seeded by the issue); later mentions resume
    it with the human's answer. Out of a session gets a short inline reply instead of a turn.
    """
    mention = slack.parse_mention(event, context)
    reply_ts = mention.thread_ts or ThreadTs(mention.message_ts)
    session = _session_for(sessions, mention.thread_ts)
    if session is None:
        slack.post_message(client, mention.channel, OUT_OF_SESSION_MESSAGE, reply_ts)
        return
    _start_or_resume_grilling(client, github_token, sessions, session, mention)


def _start_grilling(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    session: GrillingSession,
    mention: Mention,
) -> None:
    """First mention: seed a fresh Claude session from the issue and record it on the session."""
    issue = github.fetch_issue(github_token, session.issue.repo, session.issue.number)

    def run(on_chunk: claude.OnChunk) -> None:
        opened = claude.start_session(_seed(issue), session.workdir, on_chunk)
        started = replace(session, claude_session=opened.session)
        _replace(sessions, started)
        _ask_for_approval(sessions, started, opened.reply, on_chunk)

    _stream_turn(client, mention, session, run)


def _start_or_resume_grilling(
    client: WebClient,
    github_token: str,
    sessions: list[GrillingSession],
    session: GrillingSession,
    mention: Mention,
) -> None:
    claude_session = session.claude_session
    if claude_session is None:
        _start_grilling(client, github_token, sessions, session, mention)
        return
    reply_ts = mention.thread_ts or ThreadTs(mention.message_ts)
    try:
        answer = GrillingAnswer(slack.strip_mentions(mention.text))
    except EmptyAnswerError:
        slack.post_message(client, mention.channel, NUDGE_MESSAGE, reply_ts)
        return
    proposed = session.proposed_design
    says_yes = proposed is not None and one_way_doors.is_yes(answer.text)
    if says_yes and mention.user not in session.approvers:
        slack.post_message(client, mention.channel, NOT_AN_APPROVER_MESSAGE, reply_ts)
        return

    def run(on_chunk: claude.OnChunk) -> None:
        current, prompt = session, answer
        if proposed is not None and says_yes:
            _record_approval(github_token, session.issue, proposed, mention)
            on_chunk(f"✅ Recorded **{proposed.door}** as approved in {session.issue.label}.")
            prompt = _with_note(answer, one_way_doors.approved_note(proposed))
        elif proposed is not None:
            current = replace(session, proposed_design=None)
            _replace(sessions, current)
            prompt = _with_note(answer, one_way_doors.not_approved_note(proposed))
        reply = claude.resume_session(claude_session.id, prompt, session.workdir, on_chunk)
        _ask_for_approval(sessions, current, reply, on_chunk)

    _stream_turn(client, mention, session, run)


def _record_approval(
    github_token: str, ref: IssueRef, approved: ProposedDesign, mention: Mention
) -> None:
    issue = github.fetch_issue(github_token, ref.repo, ref.number)
    body = one_way_doors.with_approval(issue.body, approved, by=mention.user, on=mention.sent_on)
    github.update_issue_body(github_token, ref.repo, ref.number, body)


def _with_note(answer: GrillingAnswer, note: str) -> GrillingAnswer:
    return GrillingAnswer(f"{answer.text}\n\n{note}")


def _ask_for_approval(
    sessions: list[GrillingSession],
    session: GrillingSession,
    reply: str,
    on_chunk: claude.OnChunk,
) -> None:
    proposed = one_way_doors.proposed_design(reply)
    _replace(sessions, replace(session, proposed_design=proposed))
    if proposed is not None:
        on_chunk(one_way_doors.approval_question(proposed))


def _stream_turn(
    client: WebClient,
    mention: Mention,
    session: GrillingSession,
    run: Callable[[claude.OnChunk], None],
) -> None:
    """Runs one turn while streaming it live to the mentioner: react WORKING, stream, then DONE.

    On error the stream is finalized, a failure note is posted, and the reaction swaps to FAILED —
    so a slow or broken turn is never silent.
    """
    thread_ts = session.slack_thread.thread_ts
    slack.add_reaction(client, mention.channel, mention.message_ts, Reaction.WORKING)
    handle = slack.start_stream(client, mention.channel, thread_ts, mention.user, mention.team)
    try:
        run(_appender(client, handle, session))
    except Exception:
        logger.exception("grilling turn failed for %s", thread_ts)
        slack.stop_stream(client, handle)
        slack.post_message(client, mention.channel, TURN_FAILED_MESSAGE, thread_ts)
        _swap_reaction(
            client, mention.channel, mention.message_ts, Reaction.WORKING, Reaction.FAILED
        )
        return
    slack.stop_stream(client, handle)
    _swap_reaction(client, mention.channel, mention.message_ts, Reaction.WORKING, Reaction.DONE)


def _appender(client: WebClient, handle: StreamHandle, session: GrillingSession) -> claude.OnChunk:
    """An `OnChunk` that appends each assistant block (blank-line separated) to the live stream."""
    return lambda text: slack.append_stream(client, handle, f"{_linked(text, session)}\n\n")


def _linked(text: str, session: GrillingSession) -> str:
    parts = slack.split_markdown(MarkdownText(text))
    return "".join(_linked_part(part, session) for part in parts)


def _linked_part(part: MarkdownPart, session: GrillingSession) -> str:
    match part.kind:
        case MarkdownKind.PROSE:
            return "".join(
                _rendered(token.target, token.written, session)
                if isinstance(token, Reference)
                else token
                for token in github.parse_references(part.text)
            )
        case MarkdownKind.CODE_SPAN:
            match github.parse_references(part.code):
                case [Reference() as reference]:
                    return _rendered(reference.target, part.text, session)
            return part.text
        case MarkdownKind.VERBATIM:
            return part.text


def _seed(issue: Issue) -> str:
    """The first turn's prompt: run the /grilling skill against the issue it opened for."""
    return (
        "Use the /grilling skill to grill this GitHub issue into a spec.\n\n"
        f"{one_way_doors.INSTRUCTIONS}\n\n"
        f"# {issue.title}\n\n{issue.body}"
    )


def _rendered(target: ReferenceTarget, written: str, session: GrillingSession) -> str:
    label: str
    match target:
        case IssueRef():
            url = github.issue_url(target.repo, target.number)
            label = target.label
        case PullRequestRef():
            url = github.pr_url(target.repo, target.number)
            label = target.label
        case CodeRef():
            path = _repo_path(target.path, session.workdir)
            if path is None:
                return written
            url = github.code_url(session.issue.repo, path, target.line)
            label = written
    return slack.markdown_link(LinkUrl(url), label)


def _repo_path(written: WrittenPath, workdir: Path) -> RepoPath | None:
    clone = file_system.resolve(workdir / REPO_CLONE_DIR)
    for base in (clone, clone.parent):
        candidate = file_system.resolve(base / written)
        if not candidate.is_relative_to(clone):
            continue
        path = candidate.relative_to(clone)
        if ".git" not in path.parts and file_system.is_file(candidate):
            return RepoPath(path.as_posix())
    return None


def _session_for(
    sessions: list[GrillingSession], thread_ts: ThreadTs | None
) -> GrillingSession | None:
    """Returns the grilling session for `thread_ts`, or None if there is no session there."""
    return next((s for s in sessions if s.slack_thread.thread_ts == thread_ts), None)


def _swap_reaction(
    client: WebClient, channel: ChannelId, timestamp: MessageTs, old: Reaction, new: Reaction
) -> None:
    """Replaces one reaction with another; removing the old one is best-effort."""
    with suppress(Exception):
        slack.remove_reaction(client, channel, timestamp, old)
    slack.add_reaction(client, channel, timestamp, new)


def _replace(sessions: list[GrillingSession], new: GrillingSession) -> None:
    """Swaps the thread's session for `new` in the registry in place (the session is frozen)."""
    threads = [session.slack_thread for session in sessions]
    sessions[threads.index(new.slack_thread)] = new
