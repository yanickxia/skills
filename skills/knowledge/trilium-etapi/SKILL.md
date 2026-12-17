---
name: trilium-etapi
description: Use Trilium Notes (TriliumNext) ETAPI from the shell for /etapi/ requests, authentication, note search and editing, branches, attributes, attachments, revisions, calendar notes, ZIP import and export, metrics and backups.
---

# Trilium ETAPI

## Overview

This guide targets [TriliumNext v0.108.1](https://github.com/TriliumNext/Trilium/releases/tag/v0.108.1). Check `GET /etapi/app-info` for the running version and `GET /etapi/etapi.openapi.yaml` for its operations. The [development additions](api-reference.md#development-only-operations) cover notifications, reminders and plugins on `main`. Use them only when the target instance supports them.

Send a token for ETAPI operations except password login. Fetching the instance spec also works without authentication. Treat IDs as opaque strings, including `root` and composite branch IDs.

**Core concepts:**
- **Note** — a content unit (HTML/code/file/image/...), identified by `noteId`
- **Branch** — the parent-child relationship between two notes (the same note can be cloned under multiple parents)
- **Attribute** — a label or relation attached to a note
- **Attachment** — a binary or text payload owned by a note

## When to Use

- Bulk-create or import notes via script (daily notes, inbox, capture)
- Push content into Trilium from external systems (RSS, email, webhooks)
- Search/export Trilium content for consumption by other tools
- Trigger server-side database backups, export subtrees
- Debug ETAPI integrations (clients like trilium-py / trilium-client just wrap this API)

**Do not use** for scripts running *inside* Trilium — use the frontend/backend Script API directly, no HTTP needed.

## Setup

All examples below assume:

```bash
export TRILIUM_URL="http://localhost:37740"  # desktop instance; no trailing /etapi
export TRILIUM_TOKEN="<generate via Trilium -> Options -> ETAPI>"
```

Use the configured desktop port (often `37740` or `37840`) or the self-hosted server port (default `8080`). Since v0.104.0, desktop access defaults to localhost. Use HTTPS for remote connections.

If password login is enabled, supply `TRILIUM_PASSWORD` through the environment. When TOTP is enabled, also supply a fresh `TRILIUM_TOTP_TOKEN` for this login. Capture the new token without printing it.

```bash
TRILIUM_TOKEN=$(jq -nc '{password:env.TRILIUM_PASSWORD, tokenName:"ETAPI client"}
  + (if env.TRILIUM_TOTP_TOKEN then {totpToken:env.TRILIUM_TOTP_TOKEN} else {} end)' |
  curl -fsS "$TRILIUM_URL/etapi/auth/login" \
    -H 'Content-Type: application/json' --data-binary @- | jq -er .authToken) || exit 1
export TRILIUM_TOKEN
```

Use `Authorization: $TRILIUM_TOKEN`. The server also accepts `Bearer $TRILIUM_TOKEN` or Basic auth with username `etapi` and the token as password (`curl -u "etapi:$TRILIUM_TOKEN"`).

## Quick Reference

| Operation | Method | Path |
|-----------|--------|------|
| Health / version | GET | `/etapi/app-info` |
| Metrics | GET | `/etapi/metrics` (Prometheus) or `/etapi/metrics?format=json` |
| Search notes | GET | `/etapi/notes?search=...` |
| Read note metadata | GET | `/etapi/notes/{noteId}` |
| Read note content | GET | `/etapi/notes/{noteId}/content` |
| Write note content | PUT | `/etapi/notes/{noteId}/content` (`text/plain` or `application/octet-stream`) |
| Create note | POST | `/etapi/create-note` |
| Patch note metadata | PATCH | `/etapi/notes/{noteId}` |
| Delete note | DELETE | `/etapi/notes/{noteId}` |
| Export subtree as ZIP | GET | `/etapi/notes/{noteId}/export` (`format` = `html`, `markdown` or `share`) |
| Import ZIP | POST | `/etapi/notes/{noteId}/import` |
| Create or update branch | POST | `/etapi/branches` |
| Create attribute | POST | `/etapi/attributes` |
| Create attachment | POST | `/etapi/attachments` |
| Day note (auto-create) | GET | `/etapi/calendar/days/{YYYY-MM-DD}` |
| First day of the week | GET | `/etapi/calendar/week-first-day/{YYYY-MM-DD}` (day note) |
| Week note | GET | `/etapi/calendar/weeks/{YYYY-Www}` (needs `#enableWeekNote`) |
| Inbox | GET | `/etapi/inbox/{YYYY-MM-DD}` |
| Trigger DB backup | PUT | `/etapi/backup/{name}` |

Full endpoint, parameter, and schema reference: [api-reference.md](api-reference.md).

## Validation

Run from this skill directory. Listing and comparing operations uses `curl`, Python 3 and PyYAML. The default list uses the tested release. Compare an instance or development branch explicitly.

```bash
tests/static-validation.sh                     # offline checks
tests/static-validation.sh --upstream          # compare reference to latest release and main
scripts/list-api-endpoints.sh --kind etapi     # v0.108.1
scripts/list-api-endpoints.sh --ref latest     # latest stable release on GitHub
scripts/list-api-endpoints.sh --kind internal
scripts/list-api-endpoints.sh --ref main
scripts/list-api-endpoints.sh --url "$TRILIUM_URL/etapi/etapi.openapi.yaml"
```

`scripts/validate-live.sh` uses Bash, curl with `--fail-with-body`, and jq. Set `TRILIUM_URL` and `TRILIUM_TOKEN` for a disposable instance. It writes under `root` and attempts to delete its fixtures on exit. Use `GET /etapi/app-info` alone for a read-only health check.

- `TRILIUM_VALIDATE_CALENDAR=1` includes inbox and calendar GETs. They can create journal notes that remain after the test.
- `TRILIUM_VALIDATE_IMPORT=1` imports the exported ZIP under a temporary note. Adjust `TRILIUM_CURL_TIMEOUT` for slow imports.
- `TRILIUM_VALIDATE_BACKUP=1` creates a backup file on the server.
- With `TRILIUM_PASSWORD` the validator also tests login and revokes the newly issued token. Set `TRILIUM_VALIDATE_AUTH=0` to skip this test. Supply a fresh `TRILIUM_TOTP_TOKEN` per login if required.

`scripts/probe-internal-api.sh` checks public endpoints and access control separately. For authenticated GETs, supply `TRILIUM_SESSION_COOKIE` or use `TRILIUM_PASSWORD` to establish a session via `POST /login`. The probe discards its cookie jar on exit. `POST /api/login/token` issues an ETAPI token and does not establish a web session. `TRILIUM_INTERNAL_TOKEN` is only useful with custom servers accepting Bearer credentials on `/api`.

## Core Patterns (curl + jq)

All snippets below assume `TRILIUM_URL` and `TRILIUM_TOKEN` are exported.

### 1. Health check

```bash
curl -fsS "$TRILIUM_URL/etapi/app-info" -H "Authorization: $TRILIUM_TOKEN" | jq
```

### 2. Create a text note

```bash
curl -fsS -X POST "$TRILIUM_URL/etapi/create-note" \
  -H "Authorization: $TRILIUM_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "parentNoteId": "root",
    "title": "Hello from ETAPI",
    "type": "text",
    "content": "<p>Created via curl</p>"
  }' | jq '{noteId: .note.noteId, branchId: .branch.branchId}'
```

Returns `NoteWithBranch`: the new `note` plus the `branch` mounting it.

### 3. Replace note content

Send text, including HTML, as `text/plain`. To upload a file or image, create the note with its actual MIME type and empty content, then PUT raw bytes as `application/octet-stream`. The same content types apply to attachments.

```bash
curl -fsS -X PUT "$TRILIUM_URL/etapi/notes/$NOTE_ID/content" \
  -H "Authorization: $TRILIUM_TOKEN" \
  -H 'Content-Type: text/plain' \
  --data-binary @body.html
```

### 4. Search

```bash
# fulltext + label
curl -fsS -G "$TRILIUM_URL/etapi/notes" \
  -H "Authorization: $TRILIUM_TOKEN" \
  --data-urlencode 'search=tolkien #book' \
  --data-urlencode 'limit=10' | jq '.results[] | {noteId, title}'
```

Search syntax matches the Trilium UI search bar. Common forms: `#tag`, `#tag=value`, `note.content *= "..."`, `~relation.title = "..."`.

### 5. Tag a note

```bash
curl -fsS -X POST "$TRILIUM_URL/etapi/attributes" \
  -H "Authorization: $TRILIUM_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{
    \"noteId\": \"$NOTE_ID\",
    \"type\": \"label\",
    \"name\": \"book\",
    \"value\": \"\",
    \"isInheritable\": false
  }"
```

### 6. Day note (auto-created on demand)

```bash
TODAY=$(date +%F)
curl -fsS "$TRILIUM_URL/etapi/calendar/days/$TODAY" \
  -H "Authorization: $TRILIUM_TOKEN" | jq -er .noteId
```

### 7. Clone a note to another location (branch)

```bash
curl -fsS -X POST "$TRILIUM_URL/etapi/branches" \
  -H "Authorization: $TRILIUM_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{
    \"noteId\": \"$CHILD_ID\",
    \"parentNoteId\": \"$NEW_PARENT_ID\",
    \"prefix\": \"\",
    \"notePosition\": 100,
    \"isExpanded\": false
  }"
```

### 8. Export a subtree as ZIP

```bash
curl -fsS "$TRILIUM_URL/etapi/notes/$NOTE_ID/export?format=markdown" \
  -H "Authorization: $TRILIUM_TOKEN" -o subtree.zip
# Whole document: use noteId="root"
```

### 9. Trigger a server-side backup

```bash
curl -fsS -X PUT "$TRILIUM_URL/etapi/backup/now" \
  -H "Authorization: $TRILIUM_TOKEN"
# Writes to dataDirectory/backup/backup-now.db
```

## Common Pitfalls

- Calendar and inbox GETs can create notes. Use `GET /notes` to search without creating them.
- **Don't use zsh's lowercase `path` as a script variable.** In zsh it aliases `PATH` and can make later commands disappear.
- `PATCH /notes/{id}` accepts `title`, `type`, `mime`, `dateCreated`, `utcDateCreated` and `utcDateModified`. Use `PUT .../content` first if restoring a modification timestamp.
- `PATCH /branches/{id}` accepts `prefix`, `notePosition` and `isExpanded`. **To move a note, POST the new branch first**, verify it points to the intended parent and child, then delete the distinct old branch. Deleting the last branch deletes the note.
- **`PATCH /attributes/{id}`**: labels can only patch `value` and `position`; relations can only patch `position`. Anything else means delete + recreate.
- **`notePosition` defaults to step 10** (10/20/30...). To insert in front, use 5; to push to the end, use a large value like 1000000. After bulk reorders, call `POST /refresh-note-ordering/{parentNoteId}` so connected clients refresh.
- Check HTTP status before using a response as note data. For structured ETAPI errors, branch on `code` (e.g. `NOTE_IS_PROTECTED`).
- **`/auth/login` is rate-limited.** Too many failures returns 429 and temporarily blacklists the client IP.
- **`/auth/logout` invalidates the token used for that request.** Only run it against a temporary token, not your long-lived ETAPI token.

## Note Types

| type | Use | mime required? |
|------|-----|----------------|
| `text` | Rich text (HTML) | no |
| `code` | Source code | yes (e.g. `text/x-python`) |
| `file` | Binary file | yes |
| `image` | Image | yes (e.g. `image/png`) |
| `search` | Saved search | no |
| `book` | Folder-style container | no |
| `relationMap` | Relation map | no |
| `render` | Custom renderer | no |

You may also see these on read: `noteMap`, `mermaid`, `webView`, `shortcut`, `doc`, `contentWidget`, `launcher`.

## Workflow: Append to today's day note

For a text day note, append a paragraph with the first script argument escaped as HTML. This read-modify-write can overwrite concurrent edits. Coordinate with other writers before using it.

```bash
set -euo pipefail
TODAY=$(date +%F)
NOTE_ID=$(curl -fsS "$TRILIUM_URL/etapi/calendar/days/$TODAY" \
  -H "Authorization: $TRILIUM_TOKEN" | jq -er 'select(.type == "text") | .noteId')

body=$(mktemp)
trap 'rm -f "$body"' EXIT
curl -fsS "$TRILIUM_URL/etapi/notes/$NOTE_ID/content" \
  -H "Authorization: $TRILIUM_TOKEN" -o "$body"
jq -nr --arg time "$(date +%H:%M)" --arg text "$1" \
  '"<p>\($time) — \($text | @html)</p>"' >> "$body"

curl -fsS -X PUT "$TRILIUM_URL/etapi/notes/$NOTE_ID/content" \
  -H "Authorization: $TRILIUM_TOKEN" \
  -H 'Content-Type: text/plain' --data-binary "@$body"
```

## When You Need More

- Full endpoint, parameter, and schema reference → [api-reference.md](api-reference.md)
- Python clients: [trilium-py](https://github.com/Nriver/trilium-py) or [trilium-client](https://pypi.org/project/trilium-client/)
- TypeScript types: [trilium-api](https://www.npmjs.com/package/trilium-api)
- Search syntax: see Trilium docs → Search
