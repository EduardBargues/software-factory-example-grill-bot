"""Use cases — the program's entry points (event handlers, polls), one `*.py` each.

A use case orchestrates: it holds the grilling logic, calls the adapters, and works in the
`models/domain` vocabulary, bridging domain <-> adapter. See ADR-0001 and CODING_STANDARDS.md.
"""
