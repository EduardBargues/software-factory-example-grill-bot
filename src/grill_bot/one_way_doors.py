import re
from datetime import date

from grill_bot.models.domain import DesignText, DoorName, ProposedDesign
from grill_bot.models.slack import UserId

_PROPOSAL_HEADING = "## Design to approve: "
_PROPOSAL_RE = re.compile(rf"^{_PROPOSAL_HEADING}(?P<door>.+)$", re.MULTILINE)
_RECORD_START = "<!-- one-way-door:approved -->"
_RECORD_END = "<!-- /one-way-door:approved -->"

INSTRUCTIONS = f"""\
The user approves every one-way door before it is built: creating or changing a deep module's \
interface, breaking a consumer outside the repo, or anything else that is hard to undo, such as \
data or destructive actions. When this issue holds one, get its design approved as part of the \
grilling, one one-way door per reply:

1. Settle the design with the user first. For an interface, follow \
.claude/skills/codebase-design/DESIGN-AN-INTERFACE.md.
2. Then show it in a reply with no other questions. Start with why the change is worth making and \
where it sits, in a few plain sentences. Slack shows Mermaid as source, so describe the path in \
plain text too, and don't make an HTML page.
3. End that reply with the line `{_PROPOSAL_HEADING}<short name of the one-way door>` and, under \
it, the whole design. For an interface: its types, its field table (field, what it is for, \
example), its "when / feedback" table (each situation and what the caller gets back), and the two \
diagrams of .claude/skills/show-me/SKILL.md, "Approving a one-way door", as Mermaid blocks. For \
any other one-way door: what becomes hard to undo and who it affects. Use only `###` headings \
inside the design, keep the whole reply under 10,000 characters, and write nothing after the \
design.

The bot then asks for a yes, a no or feedback, and records the design in the issue after a yes. \
You never record or announce an approval yourself. After feedback or a question, show the whole \
updated design again in the same form, under the same name. After a no, ask what to do instead."""


def proposed_design(reply: str) -> ProposedDesign | None:
    *_, last = [None, *_PROPOSAL_RE.finditer(reply)]
    if last is None:
        return None
    design = reply[last.end() :].strip()
    if not design:
        return None
    return ProposedDesign(door=DoorName(last["door"].strip()), design=DesignText(design))


def approval_question(proposed: ProposedDesign) -> str:
    return (
        f"❓ Do you approve this design for **{proposed.door}**? Mention me with just `yes` to "
        "approve it, with `no` to reject it, or with what to change."
    )


def is_yes(answer: str) -> bool:
    return answer.strip(" \n*_`.!").casefold() == "yes"


def with_approval(body: str, approved: ProposedDesign, by: UserId, on: date) -> str:
    heading = f"## Approved design: {_with_visible_comments(approved.door)}"
    record = (
        f"{_RECORD_START}\n{heading}\n\n"
        f"**Approved** on {on.isoformat()} by Slack user `{by}`.\n\n"
        f"{_with_visible_comments(approved.design)}\n\n{_RECORD_END}"
    )
    earlier = re.compile(
        rf"{_RECORD_START}\s+{re.escape(heading)}[ \t\r]*\n.*?{_RECORD_END}", re.DOTALL
    )
    if earlier.search(body):
        return earlier.sub(lambda _: record, body, count=1)
    return f"{body}\n\n{record}".strip()


def _with_visible_comments(text: str) -> str:
    return text.replace("<!--", "&lt;!--")


def approved_note(approved: ProposedDesign) -> str:
    return (
        f'[The bot recorded the design of "{approved.door}" as approved in the issue. '
        "Carry on with the grilling.]"
    )


def not_approved_note(proposed: ProposedDesign) -> str:
    return (
        f'[The design of "{proposed.door}" is not approved: only a mention that is just `yes` '
        "approves it.]"
    )
