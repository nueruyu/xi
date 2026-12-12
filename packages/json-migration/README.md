# json-migration

A small TypeScript package for sequentially upgrading versioned JSON values.
The caller owns serialization, storage, legacy format recognition, and error handling.
The package owns the revision sequence and Zod validation.

```ts
import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'

const v0 = z.object({ name: z.string() })
const v1 = z.object({ title: z.string() })
const migrator = createJsonMigrator(v1, [
  defineMigration(v0, ({ name }) => ({ title: name })),
])

const result = migrator.migrate({ version: 0, state: { name: 'Example' } })
const document = migrator.document(result.state)
```

Each migration validates its source schema; the migrator validates the final
state, including already-current documents. Revision index i upgrades version i
to i + 1. Keep historical schemas and transformations unchanged, and append
new revisions. Reject unsupported versions instead of downgrading or
overwriting their data. Writing wraps an already-typed state with its version.
