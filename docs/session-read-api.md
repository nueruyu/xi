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
| `GET /run-history` | Bounded first page for CLI watch (64 events by default) |

Conversation navigation uses `run_page` (latest, before, after or at) and
`run_anchor` where applicable. The old session-detail projection flags are no
longer part of the API. Clients should use the explicit operation instead of
combining projection options or inferring a missing conversation page.

The selected-run archive endpoint and non-paged conversation mode were removed.
Navigation and Run state refresh always use conversation pages; the old
`GET /runs` full/delta listing was removed. Single Run reads remain available
at `GET /runs/{run_id}`. The CLI continues through the
captured run-history boundary using the existing event stream.

The search, changes, and run indexes and CLI watch do not load per-run usage
or metrics. Conversation, complete history, and single-Run detail reads still
provide their existing usage information.
