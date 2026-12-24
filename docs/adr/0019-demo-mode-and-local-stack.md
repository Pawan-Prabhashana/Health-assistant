# 19. Demo mode and a one-command local stack

- Status: Accepted
- Date: 2026-12-24

## Context

Running Sahana needed accounts with five providers. Without them the only option was the test
double, which returned canned text whatever was asked. The commands to migrate, seed, and load
the handbook were separate, and leaving one out looked like a broken app.

## Decision

- **`docker compose up --build -d` is the whole setup.** A one-shot `setup` service migrates,
  seeds, and loads the handbook before the api starts. `docker-compose.override.yml`, which
  Compose reads by itself, adds Postgres, Qdrant, and on-screen sign-in codes. Production names
  only the base file.
- **Demo mode replaces only the language model.** Sign-in, routing, retrieval, caching, and
  streaming are real. The stand-in matches keywords and quotes the handbook word for word, so it
  cannot make anything up. The interface labels it.
- **`auto` settings.** With both model keys present the app uses the real models, without any
  other change. A local OpenAI-compatible server such as Ollama works through the same settings.
- **The embedding model is part of the image**, so a container starts with no downloads.

## Consequences

- Anyone can try the project in a few minutes, offline after the build.
- Demo answers understand far less than a model and only read English.
- The image is about 90 MB larger.
