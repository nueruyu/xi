# json-migration

Sequential migrations for versioned JSON values with Zod validation.
The caller owns serialization, storage, legacy format recognition, and error handling.
The package owns the revision sequence and validation.

```ts
import { addProperty, createJsonMigrator, defineMigration, renameProperty } from 'json-migration'
import { z } from 'zod'

const v0 = z.object({ name: z.string() })
const v1 = z.object({ title: z.string(), enabled: z.boolean() })
const migrator = createJsonMigrator(1, v1, [
  defineMigration(1, v0, v1, [renameProperty('name', 'title'), addProperty('enabled', true)]),
])

const result = migrator.migrate({ version: 0, state: { name: 'Example' } })
const document = migrator.document(result.state)
```

Each revision validates both its input and output. The migrator also validates
already-current documents and states being written. Each migration declares
its target version: version 1 upgrades version 0 to version 1. The latest
version is explicit; registration rejects gaps, duplicates and invalid
versions. Registration order does not affect execution.

Schema validation may fill absent defaults but must not silently remove or
change existing data. This is checked recursively even when a Zod object
schema would strip unknown keys. Use explicit migration operations or
conversion functions to change data. Keep historical schemas and transforms
unchanged and append new revisions. Reject unsupported versions.

## Operations

Operations are composable, non-mutating transformations:

- `renameProperty(from, to)`: move an own property; skip a missing source and
  reject an existing destination. Renaming a property to itself is a no-op.
- `removeProperty(key)`: remove an own property if present.
- `addProperty(key, value)`: add a JSON default if the property is absent,
  preserving existing values including null. Object and array defaults are
  independent copies.
- `atProperty(key, ...operations)`: apply operations to a required property.
- `eachItem(...operations)`: apply operations to every array element.
- `eachProperty(...operations)`: apply operations to every value in an object.
- `transform(schema, convert)`: validate and perform a custom transformation
  at the current location.

Object operations reject non-objects; array operations reject non-arrays.
A revision can also be a single typed conversion function instead of a
sequence of operations. Use that for changes that are clearer in ordinary
TypeScript.

## Organizing revisions

Keep the initial schema in `migrations/v000.ts`. Each subsequent file
(`v001.ts`, `v002.ts`, ...) exports its schema and the migration from the
previous version. Register the revisions in `migrations/index.ts`, using the
latest schema to create the migrator. Older revision files must not import
current application models or mutable business rules.
