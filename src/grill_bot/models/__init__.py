"""Models — the data the bot passes around.

`models/{slack,github,claude}.py` each speak one vendor's language and import nothing internal
(they are the dependency leaves); `models/domain.py` composes them into the grilling domain.
See ADR-0001.
"""
