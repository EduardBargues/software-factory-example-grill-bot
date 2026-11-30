"""GitHub adapter — fetches the originating issue via the gh CLI. Only GitHub lives here."""

import json
import shutil
import subprocess  # nosec B404
from dataclasses import dataclass

from grill_bot.grilling import Issue


@dataclass(frozen=True)
class IssueRef:
    """Locates a GitHub issue: repo as 'owner/name', plus the issue number."""

    repo: str
    number: int


def fetch_issue(issue_ref: IssueRef) -> Issue:
    """Fetches the issue's title and body via the gh CLI."""
    gh = shutil.which("gh")
    if gh is None:
        raise RuntimeError("gh CLI not found on PATH; install GitHub CLI to fetch issues")
    result = subprocess.run(  # nosec B603
        [
            gh,
            "issue",
            "view",
            str(issue_ref.number),
            "--repo",
            issue_ref.repo,
            "--json",
            "title,body",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    return Issue(title=str(data.get("title", "")), body=str(data.get("body", "")))
