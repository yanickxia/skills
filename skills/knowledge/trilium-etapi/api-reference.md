# Trilium ETAPI — Full Endpoint Reference

Based on [TriliumNext v0.108.1 OpenAPI](https://github.com/TriliumNext/Trilium/blob/v0.108.1/apps/server/src/assets/etapi.openapi.yaml) and checked against the released server. Prefix the operations below with `/etapi`. Send `Authorization` except for password login. The instance also serves its own spec at `GET /etapi/etapi.openapi.yaml` without a token. See [development-only operations](#development-only-operations) for additions on `main`.

The [Internal API](https://github.com/TriliumNext/Trilium/blob/v0.108.1/apps/server/internal.openapi.yaml) uses its own paths. Ordinary authenticated `/api/...` requests need a web session.

## Servers

```
http://localhost:37740/etapi   # desktop default
http://localhost:8080/etapi    # self-hosted server default
```

---

## Notes

### `POST /create-note`
Create a note and place it in the tree.

**Request body** (`CreateNoteDef`):
| Field | Required | Notes |
|-------|----------|-------|
| `parentNoteId` | ✓ | Parent noteId (use `"root"` for the tree root) |
| `title` | ✓ | Title |
| `type` | ✓ | `text` / `code` / `file` / `image` / `search` / `book` / `relationMap` / `render` |
| `content` | ✓ | Content string |
| `mime` | code/file/image only | e.g. `application/json`, `image/png` |
| `notePosition` | | Position (step 10); use 5 to be first, 1000000 to be last |
| `prefix` | | Branch-specific title prefix (when the same note is mounted in multiple places) |
| `isExpanded` | | Folder default-expanded state |
| `noteId` | | Force a specific noteId (rarely needed) |
| `dateCreated` | | Local datetime override |
| `utcDateCreated` | | UTC datetime override |
| `utcDateModified` | | UTC modification time override. The server derives `dateModified`. |

Expect `201 NoteWithBranch` with `note` and `branch`. A duplicate `noteId` produces `409 NOTE_ALREADY_EXISTS`. Omit `branchId` even though it appears in the schema. The [v0.108.1 handler](https://github.com/TriliumNext/Trilium/blob/v0.108.1/apps/server/src/etapi/notes.ts) rejects it with `400 PROPERTY_NOT_ALLOWED`. Read `branch.branchId` from the response. For a binary file or image, create it with `content: ""` and upload the bytes separately. Images need an `image/*` MIME type.

### `GET /notes` — search
**Query params**:
| Name | Required | Notes |
|------|----------|-------|
| `search` | ✓ | Same syntax as the Trilium UI search bar |
| `fastSearch` | | `true` skips content (faster) |
| `includeArchivedNotes` | | Default excludes archived; `true` includes them |
| `ancestorNoteId` | | Restrict to a subtree |
| `ancestorDepth` | | `eq1` / `eq3` / `lt4` / `gt4` etc. |
| `orderBy` | | `title`, `#publicationDate`, `dateCreated`, `dateModified`, `contentSize`, `labelCount`, `relationCount`, ... |
| `orderDirection` | | `asc` (default) / `desc` |
| `limit` | | integer |
| `debug` | | `true` returns query parsing debug info |

**Response 200**: `SearchResponse { results: Note[], debugInfo? }`.

**Search syntax examples**:
- `tolkien` — fuzzy fulltext
- `"Two Towers"` — exact phrase
- `tolkien #book` — keyword + label
- `#book and #author=Tolkien`
- `note.content *= "magic"`
- `~author.title = "Tolkien"` (attribute on a relation target)

### `GET /notes/{noteId}`
Returns note metadata (`Note`, no content).

### `PATCH /notes/{noteId}`
Send a subset of `title`, `type`, `mime`, `dateCreated`, `utcDateCreated` and `utcDateModified`. Returns the updated `Note` (200). When migrating notes, restore `utcDateModified` after the final content write.

### `DELETE /notes/{noteId}`
Deletes the note. Response 204.

### `GET /notes/{noteId}/content`
Returns raw content with the note's MIME type. Protected content is unavailable through ETAPI, even during a protected session.

### `PUT /notes/{noteId}/content`
Send the raw body as `text/plain` for text including HTML, or `application/octet-stream` for binary data. Use `--data-binary @file` to preserve the bytes. Response 204.

### `GET /notes/{noteId}/export`
Returns a ZIP (`application/zip`). Use `noteId=root` for the whole document. The `format` query accepts `html` (default), `markdown` or `share`. HTML and Markdown exports replace protected notes with placeholders and omit their attachments. A share export fails with `NOTE_IS_PROTECTED` if the subtree contains a protected note.

### `POST /notes/{noteId}/import`
Send the ZIP itself as `application/zip` or `application/octet-stream`. A missing or empty archive can return `400 ZIP_FILE_REQUIRED`. Expect `201 NoteWithBranch`.

```bash
curl -fsS --max-time 60 "$TRILIUM_URL/etapi/notes/$NOTE_ID/import" \
  -H "Authorization: $TRILIUM_TOKEN" -H 'Content-Type: application/zip' \
  --data-binary @subtree.zip | jq -er '.note.noteId'
```

### `POST /notes/{noteId}/revision`
Snapshots the stored content (204). No query is needed. The v0.108.1 handler accepts an optional JSON body such as `{"description":"Before import"}`. The `format` query in OpenAPI has no effect on this handler.

### `GET /notes/{noteId}/revisions`
Returns `Revision[]` (200), omitting protected revisions.

### `GET /notes/{noteId}/attachments`
Returns attachments owned by the note. Response 200 = `Attachment[]`.

### `POST /notes/{noteId}/undelete`
The note must be deleted with at least one surviving parent. Expect `200 {"success":true}`. Fetch the note separately for its metadata.

### `GET /notes/history?ancestorNoteId={noteId}`
Returns `RecentChange[]` for creations, edits and deletions. `ancestorNoteId` defaults to `root`. For deleted notes, check `canBeUndeleted`.

### `GET /revisions/{revisionId}`
Returns revision metadata.

### `GET /revisions/{revisionId}/content`
Returns revision content.

---

## Branches

A branch is the parent-child relationship. The same `noteId` can have multiple branches (cloning).

### `POST /branches`
Create or update a branch. If the parent-child branch already exists, this updates its `prefix` / `notePosition` / `isExpanded`.

**Body** (`Branch`):
- `noteId` (child)
- `parentNoteId`
- `prefix` (optional)
- `notePosition` (optional)
- `isExpanded` (optional)

**Responses**:
- `200 Branch` — already existed, was updated
- `201 Branch` — newly created

### `GET /branches/{branchId}`
Returns the `Branch`.

### `PATCH /branches/{branchId}`
The [v0.108.1 handler](https://github.com/TriliumNext/Trilium/blob/v0.108.1/apps/server/src/etapi/branches.ts) accepts `prefix`, `notePosition` and `isExpanded`, including the last field omitted from the OpenAPI description. To move a note, create the destination branch first, verify its child and parent IDs, then delete the distinct old branch.

### `DELETE /branches/{branchId}`
**Warning**: if this is the last branch of the (child) note, the note is deleted too. Response 204.

---

## Attributes (labels & relations)

### `POST /attributes`
Create a single attribute.

**Body** (`Attribute`):
| Field | Notes |
|-------|-------|
| `attributeId` | Optional custom ID. A duplicate returns `409 ATTRIBUTE_ALREADY_EXISTS`. |
| `noteId` | Note to attach to |
| `type` | `label` or `relation` |
| `name` | Attribute name (`^[^\s]+`, no whitespace) |
| `value` | label: any string; relation: target noteId |
| `position` | int |
| `isInheritable` | bool; if true, descendants inherit it |

**Response 201**: `Attribute` (with `attributeId`).

### `GET /attributes/{attributeId}`
Returns the `Attribute`.

### `PATCH /attributes/{attributeId}`
- label: `value`, `position` only
- relation: `position` only
- Anything else → delete + recreate.

### `DELETE /attributes/{attributeId}`
Response 204.

---

## Attachments

Attachments hang off a Note or a Revision (the `ownerId` field).

### `POST /attachments`
**Body** (`CreateAttachment`):
| Field | Notes |
|-------|-------|
| `ownerId` | Use an existing noteId. The [create handler](https://github.com/TriliumNext/Trilium/blob/v0.108.1/apps/server/src/etapi/attachments.ts) looks up a note even though the schema also mentions revision IDs. |
| `role` | Purpose string, e.g. `image`, `file` |
| `mime` | MIME type |
| `title` | Display name |
| `content` | Optional text. For binary content, omit it and PUT the bytes after creation. |
| `position` | int |

**Response 201**: `Attachment`.

### `GET /attachments/{attachmentId}`
Returns attachment metadata (no content). Includes `contentLength`, `blobId`, etc.

### `PATCH /attachments/{attachmentId}`
**Patches `role`, `mime`, `title`, `position` only.**

### `DELETE /attachments/{attachmentId}`
Response 204.

### `GET /attachments/{attachmentId}/content`
Returns raw content with the attachment's MIME type. Protected attachments cannot be read or modified through the content endpoint.

### `PUT /attachments/{attachmentId}/content`
Send `text/plain` for text or `application/octet-stream` for raw bytes. Response 204.

---

## Calendar / Inbox

These GETs may create persistent notes. Avoid them for read-only checks.

| Endpoint | Path param | Notes |
|----------|-----------|-------|
| `GET /inbox/{date}` | `YYYY-MM-DD` | Inbox (the note tagged `#inbox`, or that date's day note) |
| `GET /calendar/days/{date}` | `YYYY-MM-DD` | Day note |
| `GET /calendar/week-first-day/{date}` | `YYYY-MM-DD` | Day note for the configured start of that week. Works without week notes. |
| `GET /calendar/weeks/{week}` | ISO `YYYY-Www`, e.g. `2026-W03` | Week note. Requires `#enableWeekNote` on the calendar root. Disabled returns `404 WEEK_NOT_FOUND`. Invalid input returns `400 WEEK_INVALID`. |
| `GET /calendar/months/{month}` | `YYYY-MM` | Month note |
| `GET /calendar/years/{year}` | `YYYY` | Year note |

All return `Note`.

---

## Misc

### `POST /refresh-note-ordering/{parentNoteId}`
Call after bulk-updating `branch.notePosition` so connected clients receive the new ordering immediately. Response 204.

### `POST /auth/login`
No token required. Send JSON with `password` and optionally `tokenName`. When TOTP is enabled, include a fresh `totpToken` string. Each code is single-use. Expect `201 {"authToken":"..."}`. A 401 can mean `TOTP_REQUIRED`, `WRONG_TOTP` or `WRONG_PASSWORD`. Repeated failures can trigger 429.

### `POST /auth/logout`
Invalidates the current token. Response 204.

### `GET /app-info`
Returns `AppInfo`:
- `appVersion` (e.g. `0.108.1`)
- `nodeVersion` (also returned by the v0.108.1 server)
- `dbVersion` (int)
- `syncVersion` (int)
- `buildDate`, `buildRevision`
- `dataDirectory`
- `clipperProtocolVersion`
- `utcDateTime`

Useful as a health/version check.

### `GET /metrics`
Returns Prometheus text by default (`format=prometheus`). Use `format=json` for `version`, `database`, `noteTypes`, `attachmentTypes`, `statistics` and `timestamp`. These are aggregate measurements.

### `PUT /backup/{backupName}`
The name becomes `backup-<name>.db`, written to the server's `dataDirectory/backup/`. `backupName` matches `[a-zA-Z0-9_]{1,32}`. Response 204.

---

## Schemas

### `EntityId`
`[a-zA-Z0-9_]{4,32}`, e.g. `evnnmvHTCgIn`. Special value: `root` (tree root).

### `LocalDateTime`
`YYYY-MM-DD HH:MM:SS.mmm±ZZZZ`, e.g. `2021-12-31 20:18:11.930+0100`.

### `UtcDateTime`
`YYYY-MM-DD HH:MM:SS.mmmZ`, e.g. `2021-12-31 19:18:11.930Z`.

### `Note`
| Field | RW | Notes |
|-------|----|-------|
| `noteId` | RO | |
| `title` | RW | |
| `type` | RW | `text` / `code` / `render` / `file` / `image` / `search` / `relationMap` / `book` / `noteMap` / `mermaid` / `webView` / `shortcut` / `doc` / `contentWidget` / `launcher` |
| `mime` | RW | |
| `isProtected` | RO | |
| `blobId` | RO | content hash ID |
| `attributes` | RO | `Attribute[]` |
| `parentNoteIds` | RO | |
| `childNoteIds` | RO | |
| `parentBranchIds` | RO | |
| `childBranchIds` | RO | |
| `dateCreated` / `utcDateCreated` | RW | LocalDateTime / UtcDateTime |
| `dateModified` | RO | Derived from the UTC value |
| `utcDateModified` | RW | UtcDateTime |

### `Branch`
| Field | RW |
|-------|----|
| `branchId` | RO |
| `noteId` (child) | RO |
| `parentNoteId` | RO |
| `prefix` | RW |
| `notePosition` | RW (int32) |
| `isExpanded` | RW |
| `utcDateModified` | RO |

### `Attribute`
| Field | Notes |
|-------|-------|
| `attributeId` | |
| `noteId` (RO) | |
| `type` | `label` / `relation` |
| `name` | `^[^\s]+` |
| `value` | label: any string; relation: target noteId |
| `position` | int32 |
| `isInheritable` | bool |
| `utcDateModified` | RO |

### `Attachment`
| Field | Notes |
|-------|-------|
| `attachmentId` (RO) | |
| `ownerId` | noteId or revisionId |
| `role` | |
| `mime` | |
| `title` | |
| `position` | int32 |
| `blobId` | content hash |
| `dateModified` / `utcDateModified` (RO) | |
| `utcDateScheduledForErasureSince` (RO) | soft-delete timestamp |
| `contentLength` | int32 |

### `Error`
Check HTTP status first. ETAPI errors usually carry this JSON shape, but rate limits, proxies and some server errors may return plain text.
```json
{
  "status": 400,
  "code": "NOTE_IS_PROTECTED",
  "message": "Note 'evnnmvHTCgIn' is protected and cannot be modified through ETAPI"
}
```
`code` is a stable string constant — branch on it programmatically.

---

## HTTP Status Cheatsheet

| Code | Meaning |
|------|---------|
| 200 | OK (GET / PATCH) |
| 201 | Created (POST resource) |
| 204 | No Content (DELETE / PUT content / backup / refresh-ordering) |
| 400 / 401 / 403 / 404 | Invalid input, missing authentication, forbidden or missing resource |
| 409 | Conflicting ID |
| 429 | `/auth/login` rate-limited |

## Development-only operations

The [main snapshot at b50ec8d](https://github.com/TriliumNext/Trilium/blob/b50ec8d34e4268230c785e0134a5b6270aac1bc2/apps/server/src/assets/etapi.openapi.yaml) adds these operations beyond v0.108.1. Check the instance spec before calling them. Notifications and reminder answers can sync across devices.

| Operation | Request and result |
|-----------|--------------------|
| `GET /notifications` | Filter by `tag`, `category` or `state`. Returns `notifications` and `version`. With the previous `version` and optional `wait` (1–60 seconds), unchanged results yield 204. |
| `POST /notifications` | Include a `title`, `noteId` or internal `link`. Reusing an ID can replace an entry. Supply the same `id` and `raisedAt` for safe retries. |
| `PATCH /notifications` | Select by filter or explicit `all=true`. Send `{"state":"seen"}` or `{"state":"read"}`. |
| `DELETE /notifications` | Select by filter or explicit `all=true`. Persistent entries remain. |
| `GET /notifications/{id}` | Read one notification. |
| `PATCH /notifications/{id}` | Update state or edit the issuing token's text, progress or actions. |
| `DELETE /notifications/{id}` | Dismiss one entry, including a persistent one. Use the reminder routes for reminders. |
| `GET /notifications/{id}/reminder` | Read `raisedAt` and available reminder actions before answering. |
| `POST /notifications/{id}/snooze` | Send `raisedAt` and optionally `duration` such as `15m`. |
| `POST /notifications/{id}/dismiss` | Send `raisedAt`. Include `start` only for an eligible reschedule. |
| `PUT /transient-notifications/{id}` | Show local progress with a `title` or `noteId`. Expires a minute after the last update. |
| `DELETE /transient-notifications/{id}` | End local progress with the issuing token. |
| `GET /reminders` | URL-encode the required `range`, e.g. `TODAY -> TODAY+6`. Returns `results`. Manage reminder definitions via the `#reminder` label. |
| `POST /plugins` | Installs or replaces a `.triliumplugin` package as `application/octet-stream` when `pluginsEnabled` is set. `reload=true` reloads all clients. Only use for a requested installation. |
