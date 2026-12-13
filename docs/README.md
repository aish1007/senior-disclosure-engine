# Design documents

The technical design, one file per section of the brief.

![Architecture overview: the production view, with the key decisions underneath](diagrams/architecture-overview.png)

| # | Section | File |
|---|---|---|
| 1 | Architecture overview: components, data flow, key decisions and the alternatives rejected | [architecture.md](architecture.md) |
| 2 | Data model: real DDL, versioning, how answers and decisions are stored | [schema.sql](schema.sql) (SQLite, loaded by the app) · [schema.postgres.sql](schema.postgres.sql) (production target) |
| 3 | Interview authoring and iteration | [templates.md](templates.md) |
| 4 | Frontend API, with example requests and responses | [api.md](api.md) · [openapi.yaml](openapi.yaml) (OpenAPI 3.1) |
| 5 | Decision logic | [decision-logic.md](decision-logic.md) |
| 6 | Operating the system | [operations.md](operations.md) |
| 7 | Rollout plan | [rollout.md](rollout.md) |
| 8 | Open questions and assumptions | [open-questions.md](open-questions.md) |

Start with [discovery.md](discovery.md): it settles the interview and decision rules on paper first, and everything else builds on it.

Diagram images are in `diagrams/`, with their editable sources next to them.
