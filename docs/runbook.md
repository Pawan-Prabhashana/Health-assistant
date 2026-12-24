# Runbook

## Local

| Task | Command |
| --- | --- |
| Start or update | `docker compose up --build -d` |
| See what is running | `docker compose ps -a` (`setup` should say `Exited (0)`) |
| Check it end to end | `python3 scripts/smoke.py` |
| Read logs | `docker compose logs -f api` |
| Stop | `docker compose down` |
| Start over with empty data | `docker compose down -v`, then start |

### If it does not start

| You see | Do this |
| --- | --- |
| `Cannot connect to the Docker daemon` | Open Docker Desktop and wait until it says it is running |
| `port is already allocated` | `SAHANA_HTTP_PORT=8090 docker compose up -d`, then open port 8090 |
| `setup` exited with another number | `docker compose logs setup` shows the reason |
| The page loads but says the assistant is not available | Open **About this assistant** to see which service is down |
| "Demo" is still shown after adding keys | The Groq key is needed. Then run `docker compose up -d` again |
| "The assistant is not available right now" | `docker compose logs api \| grep llm` shows the provider's status: 402 is no credit, 429 is out of quota, 401 is a wrong key |

## Production

Production uses managed Postgres (16 or later, with the `vector` extension available) and Qdrant, and
reads everything from `.env`.

1. `cp .env.example .env` and fill in every line marked REQUIRED, plus the model keys.
2. `docker compose -f docker-compose.yml up --build -d`. Naming the file leaves out the local
   override. `setup` migrates the database and loads the handbook each time, which is safe to repeat.
3. Put a TLS proxy in front of `127.0.0.1:8080`. It must append the caller to `X-Forwarded-For`, as
   Caddy, nginx, and Traefik do. Add HSTS there. The session cookie is only sent over HTTPS.
4. `curl -s http://127.0.0.1:8080/api/health/ready` should say `"ready": true`.

The api refuses to start in production with on-screen sign-in codes or a signing secret shorter than
32 characters.

### Sign-in codes

The api sends `{"to": "+9477...", "message": "..."}` to `SAHANA_SMS_WEBHOOK_URL`, with
`SAHANA_SMS_WEBHOOK_TOKEN` as a bearer token. Any 2xx reply counts as sent. A small function in front
of your SMS provider is enough.

### Changing the handbook

Edit the Markdown in `apps/api/data/kb` and deploy. Each file needs `title` and `source` at the top,
and each `##` heading becomes a citable section. Passages that no longer exist are removed and the
answer cache is emptied.

### Rotating secrets

Change the value in `.env` and run the deploy command again. Changing `SAHANA_AUTH_SECRET` signs
everyone out.

### Watching it

Scrape `http://api:8000/metrics` from inside the network.

| Watch | Because |
| --- | --- |
| `sahana_chat_errors_total` | Providers failing |
| `sahana_chat_turn_latency_seconds` | Slow answers, by route and outcome |
| `sahana_chat_cache_total` | A falling hit rate after a handbook change is normal, a lasting one is not |
| `sahana_llm_cost_usd_total` | Spend, by role |
| `sahana_chat_turns_total{verdict="emergency"}` | Emergencies raised |

To follow one request, take `X-Request-ID` from the response and search the logs for it.

### Known limits

- Rate limits are counted in memory, so run one api replica or move them to a shared store first.
- Model names change. When a provider retires one, set `SAHANA_GUARDRAIL_MODEL`,
  `SAHANA_ROUTER_MODEL`, `SAHANA_SYNTH_MODEL`, or `SAHANA_BACKUP_MODEL`; no rebuild is needed.

## Before real patients

This is a complete project, not a certified product. A hospital should also:

- have clinicians review the emergency wording, the keyword list, and a sample of real answers
- replace the invented handbook, and name someone who keeps it current
- add a second proof of identity, since phone numbers are recycled
- agree data processing terms with each AI provider and complete a PDPA assessment
- decide how long conversations are kept; nothing expires them today
- translate the interface, and test emergency phrases in Sinhala and Tamil with native speakers
- back up Postgres and rehearse a restore
