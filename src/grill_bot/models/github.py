"""GitHub-language models — how the grilling refers to and holds a GitHub issue."""

from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

# A GitHub repository as "owner/name", and an issue number. Distinct nominal types so a repo
# string or an issue number can't be passed where some other string/int is expected.
RepoName = NewType("RepoName", str)
IssueNumber = NewType("IssueNumber", int)
WebUrl = NewType("WebUrl", str)
RepoPath = NewType("RepoPath", str)
LineNumber = NewType("LineNumber", int)
WrittenPath = NewType("WrittenPath", str)
ReferenceText = NewType("ReferenceText", str)


class Label(StrEnum):
    """The labels that drive the grilling lifecycle (home-repo ADR-0005).

    An escalation carries `GRILL` until a session opens, when it is swapped for `ACTIVE`. The swap
    is the re-open guard, since the poll only looks for `GRILL`.
    """

    GRILL = "agent:grill-with-docs"
    ACTIVE = "grilling:active"


@dataclass(frozen=True)
class IssueRef:
    """Locates the GitHub issue a thread is grilling: repo as 'owner/name', plus the number."""

    repo: RepoName
    number: IssueNumber

    @property
    def label(self) -> ReferenceText:
        return ReferenceText(f"{self.repo}#{self.number}")


@dataclass(frozen=True)
class PullRequestRef:
    repo: RepoName
    number: IssueNumber

    @property
    def label(self) -> ReferenceText:
        return ReferenceText(f"{self.repo}#{self.number}")


@dataclass(frozen=True)
class CodeRef:
    path: WrittenPath
    line: LineNumber


ReferenceTarget = IssueRef | PullRequestRef | CodeRef


@dataclass(frozen=True)
class Reference:
    written: ReferenceText
    target: ReferenceTarget


@dataclass(frozen=True)
class Issue:
    """The grilling's originating issue: its title and body."""

    title: str
    body: str
