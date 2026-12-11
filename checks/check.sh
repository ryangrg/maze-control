#!/bin/bash
# The coding standard's local checks (Docs/coding_standard.md, section 9).
#   checks/check.sh          check only; exit status 1 if anything fails
#   checks/check.sh --fix    also apply the formatter and the safe lint fixes
# Needs uv (https://docs.astral.sh/uv/); the tools run at the versions pinned here.
cd "$(dirname "$0")/.." || exit 1
RUFF="uvx -q ruff@0.17.7"
MYPY="uvx -q --with PyQt5-stubs==5.15.6.0 --with numpy mypy@2.4.1"
failed=0
step() { echo "== $1"; shift; "$@" || failed=1; }

if [ "$1" = "--fix" ]; then
    $RUFF format
    $RUFF check --fix
fi
set -o pipefail
# each step prints its last lines only; run the tool itself for the full list
step "format" eval "$RUFF format --check --output-format concise 2>&1 | tail -n 25"
step "lint" eval "$RUFF check --output-format concise 2>&1 | tail -n 25"
step "types" eval "$MYPY 2>&1 | grep -v ': note:' | tail -n 25"

echo "== compile"
git ls-files '*.py' | while read -r file; do
    python3 -m py_compile "$file" 2>&1 | tail -1
done | grep . && failed=1

# Section 8 of the standard: nothing private in a public repository. Tracked files and files
# staged for commit are scanned; loopback and documentation addresses are allowed.
echo "== scan"
found=$( (git ls-files; git diff --cached --name-only --diff-filter=A) | sort -u | while read -r file; do
    [ -f "$file" ] || continue
    case "$file" in (*.png|*.jpg|*.pdf|*.xlsx|*.stl|*.step|*.f3d|*.mp4|*.avi) continue ;; esac
    grep -nHIE '\b[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\b' "$file" |
        grep -vE '\b(127\.[0-9]+\.[0-9]+\.[0-9]+|0\.0\.0\.0|192\.0\.2\.[0-9]+|255\.255\.255\.[0-9]+)\b' |
        grep -vE '==[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+'  # a pinned package version, not an address
    grep -nHIE '[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.(com|edu|org|net)\b' "$file" | grep -v 'noreply@'
    grep -nHIiE '(password|passwd|secret|api_key|token)\s*=\s*["'"'"'][^"'"'"']+' "$file"
done)
if [ -n "$found" ]; then echo "$found" | cut -c1-160; failed=1; fi
tracked=$(git ls-files | grep -E '\.(db|sqlite)$|(^|/)(local_config|actuator_parameters|state_variables_ryan|syringe_pump_parameters_list_30ml)\.json$')
if [ -n "$tracked" ]; then echo "must not be committed: $tracked"; failed=1; fi

[ $failed = 0 ] && echo "all checks passed" || echo "CHECKS FAILED"
exit $failed
