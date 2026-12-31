#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

fail() {
  printf 'FAIL: %s\n' "$*" >&2
  exit 1
}

make_dir=$(make print | awk '/^dir:/ {print $2}')
[[ "$make_dir" == "douyin-tiktok-api" ]] || fail "Makefile SKILL_DIR must be douyin-tiktok-api, got '$make_dir'"
[[ -x scripts/dtk-api ]] || fail "scripts/dtk-api must exist and be executable"
[[ -f api-reference.md ]] || fail "api-reference.md is missing"

first_line=$(head -n 1 SKILL.md)
[[ "$first_line" == '---' ]] || fail 'SKILL.md must start with YAML frontmatter'
grep -q '^name: douyin-tiktok-api$' SKILL.md || fail 'frontmatter name mismatch'
grep -q '^description: ' SKILL.md || fail 'frontmatter description is missing'

for term in DTK_BASE_URL DTK_API_KEY DTK_OPENAPI openapi.json --follow --output .data.data nas-home; do
  grep -Fq -- "$term" SKILL.md || fail "SKILL.md must document $term"
done
for term in ParseRequest DownloadRequest TranscriptionRequest TASK_NOT_FOUND FORBIDDEN_SCOPE '--follow-timeout'; do
  grep -Fq -- "$term" api-reference.md || fail "api-reference.md must document $term"
done

scripts/dtk-api --help >/dev/null
bash -n tests/static-validation.sh

PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
from pathlib import Path
for path in (Path('scripts/dtk-api'), Path('tests/test_client.py')):
    compile(path.read_text(encoding='utf-8'), str(path), 'exec')
PY

PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v

printf 'static validation passed\n'
