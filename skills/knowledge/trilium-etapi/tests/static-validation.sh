#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

fail() {
  printf 'FAIL: %s\n' "$*" >&2
  exit 1
}

make_dir=$(make print | awk '/^dir:/ {print $2}')
[[ "$make_dir" == "trilium-etapi" ]] || fail "Makefile SKILL_DIR must be trilium-etapi, got '$make_dir'"

[[ -x scripts/list-api-endpoints.sh ]] || fail "scripts/list-api-endpoints.sh must exist and be executable"
[[ -x scripts/validate-live.sh ]] || fail "scripts/validate-live.sh must exist and be executable"
[[ -x scripts/probe-internal-api.sh ]] || fail "scripts/probe-internal-api.sh must exist and be executable"

grep -q 'TRILIUM_TOKEN' SKILL.md || fail "SKILL.md must document TRILIUM_TOKEN"
grep -q 'validate-live.sh' SKILL.md || fail "SKILL.md must document live validation"
grep -q 'probe-internal-api.sh' SKILL.md || fail "SKILL.md must document Internal API probing"

for script in scripts/*.sh; do
  bash -n "$script"
  "$script" --help >/dev/null
done

tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT
cat > "$tmpdir/spec.yaml" <<'YAML'
openapi: 3.0.3
paths:
  /notes/{noteId}:
    parameters: []
    patch: {summary: Edit}
    get: {summary: Read}
  /create-note:
    post: {summary: Create}
components:
  schemas:
    Example:
      properties:
        delete: {type: string}
YAML
printf '%s\n' 'GET /notes/{noteId}' 'PATCH /notes/{noteId}' 'POST /create-note' > "$tmpdir/expected"
scripts/list-api-endpoints.sh --url "file://$tmpdir/spec.yaml" > "$tmpdir/list"
diff -u "$tmpdir/expected" "$tmpdir/list"

printf '%s\n' '<span type="get">get</span><span class="path">/app-info</span>' > "$tmpdir/redoc"
[[ $(scripts/list-api-endpoints.sh --url "file://$tmpdir/redoc") == 'GET /app-info' ]] || fail 'legacy Redoc'
for content in 'paths: {}' '<html>Not found</html>'; do
  printf '%s\n' "$content" > "$tmpdir/empty"
  if scripts/list-api-endpoints.sh --url "file://$tmpdir/empty" >/dev/null 2>&1; then
    fail 'empty endpoint list accepted'
  fi
done

if [[ $# -gt 0 ]]; then
  [[ "$1" == --upstream && $# == 1 ]] || fail "usage: $0 [--upstream]"
  # Compare the documented operations (headings and first table cells) by
  # method + path. Ignore query strings and examples in the surrounding text.
  for ref in latest main; do
    scripts/list-api-endpoints.sh --ref "$ref" > "$tmpdir/$ref"
    awk -F'`' -v ref="$ref" '
      /^## Development-only operations/ && ref == "latest" {exit}
      ($1 == "### " || $1 == "| ") && $2 ~ /^[A-Z]+ \// {
        sub(/\?.*/, "", $2)
        print $2
      }
    ' api-reference.md | LC_ALL=C sort > "$tmpdir/reference"
    diff -u "$tmpdir/$ref" "$tmpdir/reference" || fail "ETAPI mismatch against $ref"
  done
fi

printf 'static validation passed\n'
