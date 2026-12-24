# 18. Safety screen, shared history, and records without a model

- Status: Accepted
- Date: 2026-12-24

## Context

Four weaknesses showed up when the whole system was run and questioned:

1. "I can't breathe" depended on a model answering well, and got a generic reply in one mode.
2. The guardrail and router saw only the last message, so "and on Sundays?" was judged
   without knowing what it was about.
3. Patient records were sent to a model to be phrased nicely.
4. The cache stored answers to follow-ups and live web results, which are wrong for the next
   person who asks.

## Decision

- **Emergencies are matched before any model call.** A keyword screen (English and some
  Sinhala) returns a fixed message with 1990, or 1926 for a crisis. The guardrail model can
  also raise an emergency, as a wider net. This path works with every provider down.
- **Memory recall publishes the conversation to the other parallel tasks** as soon as it has
  it, a few milliseconds in. The router also writes a complete English version of a follow-up
  or a Sinhala or Tamil question, which is what the handbook is searched with.
- **The router is cancelled once it cannot matter**, which is after a refusal, an emergency, or
  a cache hit. It is the slowest of the five tasks, so those replies no longer wait for it.
- **Records are written by code.** The reply is built from database rows, and history shows
  models a placeholder where a record was.
- **Only handbook answers to first questions are cached.** On top of the vector similarity, the
  two questions must share the same content words, because "visiting hours" and "ICU visiting
  hours" score as near-identical.

## Consequences

- The keyword screen will sometimes escalate a harmless message. One extra message is a small
  price.
- The cache hits less often, and only when it is right.
- The screen covers only some Sinhala phrases and no Tamil yet; those rely on the model.
