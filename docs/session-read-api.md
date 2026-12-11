# Session read API

The session read operations have separate contracts. Paths below are relative to
`/api/sessions/{session_id}`.

| Operation | Purpose |
| --- | --- |
| `GET` (base path) | Complete session history, including tool output, for export and CLI JSON output |
| `GET /run-page` | Bounded page of Runs and their events, with coverage, navigation metadata and live resume cursor |
| `GET /searchable-messages` | Runs and searchable messages, with deferred bodies where applicable |
| `GET /changes` | Run previews and change events |
| `GET /run-list` | Session metadata and run previews for CLI listing |
| `GET /activity` | Compact activity after a cursor for live catch-up |
| `GET /run-event-page` | Bounded page of one Run's events for CLI watch (64 events by default) |

Run page navigation uses `run_page` (latest, before, after or at) and
`run_anchor` where applicable. The old session-detail projection flags are no
longer part of the API. Clients should use the explicit operation instead of
combining projection options or inferring a missing conversation page.

The selected-Run archive endpoint and non-paged conversation mode were removed.
Navigation and Run state refresh always use Run pages; the old
`GET /runs` full/delta listing was removed. Single Run reads remain available
at `GET /runs/{run_id}`. The CLI continues through the
captured run-event-page boundary using the existing event stream.

The searchable messages, session changes, Run list and CLI watch do not load per-Run usage
or metrics. Run pages, complete history, and single-Run detail reads still
provide their existing usage information.
