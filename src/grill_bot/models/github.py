"""GitHub-language models — how the grilling refers to and holds a GitHub issue."""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

# A GitHub repository as "owner/name", and an issue number. Distinct nominal types so a repo
# string or an issue number can't be passed where some other string/int is expected.
RepoName = NewType("RepoName", str)
IssueNumber = NewType("IssueNumber", int)

# Inverse of IssueRef.url: pulls "owner/name" and the number back out of an issue web URL.
_ISSUE_URL = re.compile(r"https://github\.com/(?P<repo>.+)/issues/(?P<number>\d+)")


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
    def url(self) -> str:
        """The issue's web URL on GitHub."""
        return f"https://github.com/{self.repo}/issues/{self.number}"

    @classmethod
    def from_url(cls, url: str) -> "IssueRef | None":
        """Parse an issue web URL back into an IssueRef, or None if it isn't one.

        The inverse of `url`: round-trips any IssueRef. Returns None for anything that isn't an
        issue URL (a PR URL, a bare string, or a trailing-slash/trailing-space variant).
        """
        match = _ISSUE_URL.fullmatch(url)
        if match is None:
            return None
        return cls(repo=RepoName(match["repo"]), number=IssueNumber(int(match["number"])))


@dataclass(frozen=True)
class Issue:
    """The grilling's originating issue: its title and body."""

    title: str
    body: str
