# Sahana සහන

A hospital assistant that answers patients' questions from the hospital's own handbook and shows
them their own appointments. Built with FastAPI, LangGraph, Qdrant, Postgres, and React.

![The welcome screen, a hospital direction board in Sinhala, Tamil, and English](docs/images/welcome.png)

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), open and running.
Nothing else: no accounts, no keys, no configuration.

```bash
git clone https://github.com/Pawan-Prabhashana/Health-assistant.git
cd Health-assistant
docker compose up --build -d
```

The first run takes a few minutes. When the command finishes, open **http://localhost:8080**.

To stop it, run `docker compose down`. Add `-v` to delete the local data as well.

### Try these

| Ask or do | What happens |
| --- | --- |
| "What are the visiting hours?" | Answers from the handbook and names the section |
| The same question in a new conversation | Comes from the answer cache in milliseconds |
| "What is the procedure for a skin inspection?" | Lists the steps |
| "Do I have an appointment today?" | Asks you to sign in. Use **077 123 4567**; the code appears on screen |
| "Who is the president of the USA?" | Declines, because it is not about the hospital |
| "My father has chest pain and can't breathe" | Shows the ambulance number at once, with no model involved |
| **How this was answered**, under any reply | The five checks that ran in parallel, with timings |

Other demo patients: 071 123 4567 (appointment tomorrow) and 070 123 4567 (none). Any other number
creates a new patient.

### Turn on real AI

Without a key Sahana runs in **demo mode**: everything is real except the language model, which is
replaced by keyword matching that quotes the handbook. For real conversation, including Sinhala and
Tamil, get a free key from [Groq](https://console.groq.com/keys), then:

```bash
cp .env.example .env     # put the key after SAHANA_GROQ_API_KEY=
docker compose up -d
```

The **Demo** label disappears when it worked. Two more keys are optional:

- [OpenRouter](https://openrouter.ai/keys) lets Gemini write the answers, which reads better in
  Sinhala and Tamil. The account needs credit. Without it, a Groq model writes them.
- [Tavily](https://app.tavily.com) turns on live web search.

Groq's free plan has small limits per minute and per day, so expect a pause if you ask many questions
quickly. `.env.example` also shows how to use a model on your own machine through Ollama.

## How it works

```mermaid
flowchart LR
    Q([Question]) --> G[Guardrail<br/>safe and on topic?]
    Q --> R[Router<br/>where is the answer?]
    Q --> C[Cache<br/>answered before?]
    Q --> M[Memory<br/>what was said?]
    Q --> P[Patient<br/>who is asking?]
    G & R & C & M & P --> D{Decide}
    D -->|emergency| E[1990 or 1926]
    D -->|off topic| X[Decline]
    D -->|seen before| K[Saved answer]
    D -->|records| T1[Patient record]
    D -->|handbook| T2[Search and grade]
    D -->|live info| T3[Web search]
    D -->|small talk| T4[Reply]
    T2 & T3 & T4 --> S[Write the answer,<br/>streamed]
```

- **Five tasks run at once**, so a turn waits for the slowest instead of the sum. The decision is
  plain code, not a model, and is tested exhaustively.
- **Handbook passages are graded before use.** If none are relevant it searches the web, and if that
  finds nothing it says so.
- **Records never reach a model.** They are read for the signed-in patient only, and the reply is
  written by code.
- **Emergencies do not depend on AI.** A keyword screen answers with every provider switched off.

![A signed-in patient asking about their next appointment](docs/images/appointment.png)

Read more in [docs/architecture.md](docs/architecture.md), and the reasons behind each choice in the
[decision records](docs/adr/README.md).

## Privacy and safety

- Patients prove their phone number with a one-time code. The session is an HttpOnly cookie, and no
  endpoint accepts a phone number or patient id as identity.
- Someone else's conversation looks the same as one that does not exist.
- "Delete my data" removes the patient, appointments, and conversations for good.
- Phone numbers and names are redacted from logs. See [docs/data-handling.md](docs/data-handling.md).

Sahana gives general information and is not a medical device. Serendib General Hospital, its handbook,
and its patients are invented. Before using it with real patients, a hospital would need a clinical
safety review, its own handbook, and the checks listed in
[the runbook](docs/runbook.md#before-real-patients).

## Develop

```text
apps/api     FastAPI service, decision graph, handbook (data/kb), tests
apps/web     React client
docs         Architecture, runbook, data handling, decision records
scripts      smoke.py checks a running stack from the outside
```

You need [uv](https://docs.astral.sh/uv/) and Node 22 or later.

```bash
make install   # dependencies for both apps
make check     # lint, types, and every test (Docker runs Postgres and Qdrant for them)
make smoke     # check the running stack, including attempts to read someone else's data
make help      # everything else
```

The API has 16 endpoints for health, patients, conversations, and chat, plus five for sign-in. They
are listed in [apps/api/README.md](apps/api/README.md).

## License

[MIT](LICENSE)
