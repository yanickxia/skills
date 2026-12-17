#!/usr/bin/env bash
set -euo pipefail

kind=etapi
ref=v0.108.1
url=
timeout=${TRILIUM_DOCS_TIMEOUT:-60}

usage() {
  cat <<'USAGE'
Usage: scripts/list-api-endpoints.sh [--kind etapi|internal] [--ref REF] [--url URL]

List unique "METHOD /path" entries from Trilium OpenAPI (Python 3 + PyYAML).
Defaults to the tested release. Use --ref latest, --ref main or a tag.
Override with --url for instance YAML, file:// or legacy Redoc.
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --kind|--ref|--url)
      [[ -n "${2:-}" ]] || { usage >&2; exit 2; }
      case "$1" in
        --kind) kind=$2 ;;
        --ref) ref=$2 ;;
        --url) url=$2 ;;
      esac
      shift 2
      ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

case "$kind" in
  etapi) spec=src/assets/etapi.openapi.yaml ;;
  internal) spec=internal.openapi.yaml ;;
  *) printf 'invalid --kind: %s\n' "$kind" >&2; exit 2 ;;
esac
if [[ -z "$url" && "$ref" == latest ]]; then
  ref=$(curl -fsSL --max-time "$timeout" https://api.github.com/repos/TriliumNext/Trilium/releases/latest |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])')
fi
url=${url:-"https://raw.githubusercontent.com/TriliumNext/Trilium/$ref/apps/server/$spec"}

tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl -fsSL --compressed --max-time "$timeout" -o "$tmp" -- "$url"

python3 - "$tmp" <<'PY'
import re
import sys
from pathlib import Path

source = Path(sys.argv[1]).read_text(encoding="utf-8-sig")
methods = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
if source.lstrip().startswith("<"):
    # Keep --url compatible with the old, statically rendered Redoc pages.
    entries = re.findall(r'<span type="(\w+)"[^>]*>[^<]*</span>\s*<span[^>]*>(/[^<]+)</span>', source)
else:
    try:
        import yaml
    except ImportError:
        sys.exit("OpenAPI parsing requires PyYAML for python3")
    try:
        spec = yaml.safe_load(source)
    except yaml.YAMLError as exc:
        sys.exit(f"Invalid OpenAPI document: {exc}")
    if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
        sys.exit("Expected an OpenAPI document with a paths object")
    entries = [(method, path) for path, item in spec["paths"].items()
               if isinstance(path, str) and path.startswith("/") and isinstance(item, dict)
               for method, operation in item.items() if isinstance(operation, dict)]

endpoints = sorted({f"{method.upper()} {path}" for method, path in entries if method in methods})
if not endpoints:
    sys.exit("No API operations found in the supplied document")
print("\n".join(endpoints))
PY
