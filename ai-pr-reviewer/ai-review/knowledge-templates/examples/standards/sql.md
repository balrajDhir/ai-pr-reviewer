---
status: accepted
applies_to: *.sql, db/*, */migrations/*
priority: 55
description: Rules for SQL scripts and schema changes
---
# SQL Standards

## 1. Schema changes (SQL)

- **SQL-1** (major) Never edit a migration that has already been applied. Add a new migration instead.
- **SQL-2** (major) Schema changes must be backward compatible with the running version of the application: add columns as nullable or with a default, and drop or rename in a later migration (expand, then contract).
- **SQL-3** (major) New or changed `UPDATE` and `DELETE` statements must have a `WHERE` clause, unless the whole table is intentionally changed and a comment says so.
- **SQL-4** (minor) A new column used in filters or joins needs an index decision noted in the pull request.
- **SQL-5** (minor) No `SELECT *`. Name the columns you need.
- **SQL-6** (nit) Name tables and columns in `snake_case`; primary keys are called `id`.
