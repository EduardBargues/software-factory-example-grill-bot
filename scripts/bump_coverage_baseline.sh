#!/usr/bin/env bash
#
# Coverage ratchet (local commit hook). After the pytest hook has run, this raises the
# committed overall-coverage baseline (fail_under in pyproject.toml) when coverage has
# improved — so the bump travels through the PR and a merge is the only thing that
# updates main.
#
# Behaviour:
#   - in CI (CI=true)                        -> no-op (CI must never modify the repo).
#   - coverage improved beyond the baseline  -> rewrite fail_under and exit non-zero,
#     so the commit is blocked once; re-stage the bumped pyproject.toml and commit again.
#   - coverage unchanged/at the baseline     -> no-op, exit 0.
# Regressions below the baseline are caught by the pytest fail_under gate, not here.
set -euo pipefail

# Never ratchet in CI. The baseline is raised by human commits; CI (the brakes job,
# agent-implement, agent-review) must never modify the repo. GitHub Actions — and
# essentially every CI — sets CI=true, so this no-ops there while still running locally.
if [ -n "${CI:-}" ]; then
  exit 0
fi

# Need the coverage data the pytest hook just wrote; if it's absent, there's nothing
# to measure (don't guess).
if [ ! -f .coverage ]; then
  exit 0
fi

line="$(uv run coverage report | awk '/^TOTAL/{gsub(/%/,"",$NF); print $2, $NF}')"
stmts="${line% *}"
pct="${line#* }"
floor="${pct%.*}"       # integer floor of the overall percentage
cap=90                  # never exceed the diff-cover patch bar (and never demand 100%)

# A near-empty scaffold is trivially ~100% covered; don't lock in a floor until there
# is a meaningful amount of code to measure.
if [ "${stmts:-0}" -lt 10 ]; then
  exit 0
fi

new="$floor"
[ "$new" -gt "$cap" ] && new="$cap"
current="$(grep -oE '^fail_under = [0-9]+' pyproject.toml | grep -oE '[0-9]+$' || echo 0)"

if [ "$new" -le "${current:-0}" ]; then
  exit 0
fi

# -i.bak + rm keeps this portable across GNU and BSD/macOS sed.
sed -i.bak "s/^fail_under = .*/fail_under = ${new}/" pyproject.toml && rm -f pyproject.toml.bak
echo "Coverage improved to ${pct}% — raised the baseline ${current}% -> ${new}% in pyproject.toml."
echo "Commit the updated pyproject.toml and push again."
exit 1
