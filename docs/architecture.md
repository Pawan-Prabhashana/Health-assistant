# Architecture

## Containers

```mermaid
flowchart LR
    B[Browser] -->|8080| W[web<br/>nginx and the React app]
    W -->|/api| A[api<br/>FastAPI]
    A --> PG[(Postgres)]
    A --> QD[(Qdrant)]
    A --> GR[Groq<br/>guardrail, router, grader]
    A --> OR[OpenRouter<br/>answers]
    A --> TV[Tavily<br/>web search]
    S[setup<br/>runs once] --> PG & QD
```

The browser only ever talks to `web`, so there is one origin, no CORS, and the session cookie can be
strict. `setup` applies migrations and loads the handbook before `api` starts. Locally, Compose also
runs Postgres and Qdrant; in production those are managed services.

## A chat turn

`POST /chat` and `POST /chat/stream` run the same pipeline. The second sends the answer as it is
written.

1. **Authorise.** The cookie gives a patient or guest id. The thread must belong to that caller. The
   database connection is released before any model is called.
2. **Fan out.** Five tasks start together:

   | Task | Work | Model |
   | --- | --- | --- |
   | Guardrail | Emergency keywords, then: is it safe and about the hospital? | `gpt-oss-20b` on Groq |
   | Router | Record, handbook, web, or small talk? Rewrites follow-ups | `gpt-oss-120b` on Groq |
   | Cache | Nearest earlier question | none (local embeddings) |
   | Memory | Summary and last six messages | none |
   | Patient | Is the signed-in patient still on file? | none |

   Memory shares the conversation with the two classifiers as soon as it is read. When the guardrail
   or cache settles the outcome, the router is cancelled.
3. **Decide.** A pure function picks exactly one outcome, in this order: emergency, off topic, cache
   hit, proceed. A missing guardrail result refuses. A missing or unsure route goes to the handbook,
   which can only quote approved text or say it found nothing.
4. **Act.** One tool runs:
   - **Record** reads the caller's own row and writes the reply in code.
   - **Handbook** retrieves four passages, drops weak matches, has a model grade the rest, and falls
     back to web search when none are relevant (corrective RAG).
   - **Web** searches with Tavily. Without a key, the handbook is tried instead.
   - **Small talk** needs no lookup.
5. **Answer.** `gemini-3.5-flash-lite` writes from the tool's result only, in the language of the
   question. Sources are attached by code. Replies that no model writes, such as emergencies and
   appointments, are kept in Sinhala, Tamil, and English.
6. **Save.** Both messages are stored, then the summary and cache are updated in the background. If
   the reader leaves mid-reply, the part that was written is kept and marked incomplete.

## Data

| Store | Holds |
| --- | --- |
| Postgres | Patients, appointments, sign-in codes (hashed), conversations, messages, summaries |
| Qdrant `sahana_kb` | Handbook passages |
| Qdrant `sahana_cag` | Cached answers to handbook questions, for a day |

Handbook passages use OpenAI embeddings when a key is set and local MiniLM otherwise. Loading the
handbook detects a change of model, rebuilds the collection, and empties the cache.

## When something fails

| Failure | Effect |
| --- | --- |
| A model fails, or its account has no credit or quota | A backup model on Groq takes over at once, and the first is tried again later |
| The backup fails too | Emergencies still work. Other questions get a clear 503, and nothing is saved |
| Router fails | The handbook is used |
| Grader fails | Ungraded passages are used, and the writer is told to say if they do not help |
| Qdrant is down | The cache is skipped. Handbook questions say the handbook is unavailable |
| Web search fails | It says live information is unavailable |
| Postgres is down | The api reports not ready, and chat returns an error |

Calls to models time out after 15 seconds and are retried twice for timeouts, rate limits, and server
errors. A stream that has started is never retried.

## Observability

Each request has an id, in every log line and in the `X-Request-ID` header. `/metrics` counts turns,
latency, cache results, tokens, and estimated cost, and is reachable only inside the network. Each
reply carries a trace of the steps behind it, with timings and no personal data.
