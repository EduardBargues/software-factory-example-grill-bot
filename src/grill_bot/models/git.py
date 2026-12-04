"""Git-language models — how the grilling bot refers to a repository to clone."""

from typing import NewType

# An https URL a `git clone` can fetch. A distinct nominal type, not a bare string.
CloneUrl = NewType("CloneUrl", str)
