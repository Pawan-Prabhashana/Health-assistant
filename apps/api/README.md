# Sahana API

FastAPI service with the decision graph, sign-in, patient records, and the handbook.

```bash
uv sync --extra dev
uv run pytest                              # Docker provides Postgres and Qdrant; without it those tests skip
uv run pytest -m "not pg and not qdrant"   # the fast ones
```

`make dev`, from the repository root, starts the data stores in Docker and the api on this machine
with reload. Every setting, with its default and meaning, is in `src/sahana_api/config.py`.

## Endpoints

"Caller" means a signed-in patient or a guest, identified by the session cookie.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| GET | `/health/live` | anyone | The process is up |
| GET | `/health/ready` | anyone | Every dependency works (503 if not) |
| GET | `/config` | anyone | Hospital name, assistant mode, features |
| GET | `/patients/me` | patient | Own record |
| PATCH | `/patients/me` | patient | Change own name |
| DELETE | `/patients/me` | patient | Erase everything |
| GET | `/patients/me/appointments` | patient | Own appointments |
| POST | `/sessions` | caller | Start a conversation |
| GET | `/sessions` | caller | Own conversations, latest first |
| GET | `/sessions/{id}` | owner | One conversation (`?include=messages`) |
| DELETE | `/sessions/{id}` | owner | Delete it |
| POST | `/chat` | owner | Ask, and wait for the whole answer |
| POST | `/chat/stream` | owner | Ask, and receive events: `routing`, `delta`, `final`, `error` |
| GET | `/chat/history` | owner | Messages, latest page first |
| POST | `/chat/summarize` | owner | Refresh the running summary |
| DELETE | `/chat/memory` | owner | Clear messages and summary |

Sign-in:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/auth/session` | Who the cookie belongs to |
| POST | `/auth/guest` | Start as a guest |
| POST | `/auth/code` | Send a one-time code |
| POST | `/auth/verify` | Exchange the code for a session |
| POST | `/auth/logout` | End the session |

Errors share one shape: `{"error": {"code", "message", "fields"}}`. `/metrics` serves Prometheus
metrics and is not published by nginx.

## Layout

```text
auth/          codes, session tokens, who is calling
chat/          runs a turn and saves it
graph/         the five parallel tasks, the decision, the pipeline
tools/         record, handbook, web, small talk, and the writer
kb/            loading and searching the handbook
cag/           the answer cache
llm/           provider client, retries, demo model, test double
memory/        recall and summaries
models/ repositories/ schemas/ routers/    data and HTTP
bootstrap.py   migrate, seed, and load the handbook
```

After changing a request or response, refresh the web client's types with `make types`.
