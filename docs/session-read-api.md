# Session read API

The session read operations have separate contracts. Paths below are relative to
`/api/sessions/{session_id}`.

| Operation | Purpose |
| --- | --- |
| `GET` (base path) | Complete session history, including tool output, for export and CLI JSON output |
| `GET /conversation` | Bounded conversation page, with coverage, navigation metadata and live resume cursor |
| `GET /search-index` | Run and searchable message index, with deferred bodies where applicable |
| `GET /changes-index` | Run previews and change events |
| `GET /run-index` | Session metadata and run previews for CLI listing |
| `GET /activity` | Compact activity after a cursor for live catch-up |
| `GET /archived-activity` | Compact activity for selected run IDs |
| `GET /run-history` | Run-scoped history for CLI watch |

Conversation navigation uses `run_page` (latest, before, after or at) and
`run_anchor` where applicable. The old session-detail projection flags are no
longer part of the API. Clients should use the explicit operation instead of
combining projection options or inferring a missing conversation page.
