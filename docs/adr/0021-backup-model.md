# 21. A backup model for every role

- Status: Accepted
- Date: 2026-12-24

## Context

With real keys, every written answer failed while classification worked. The OpenRouter account had no
credit and returned 402, and nothing else could write. Groq's free plan also allows few requests per
minute and per day, counted for each model separately.

## Decision

- **Every role has a stand-in**, one Groq model that covers a failure of any of the three. It is a
  different model from the classifiers, so it has its own quota.
- **The switch is immediate.** The first model is not retried while a stand-in is ready. It is left
  alone for ten minutes after an account error and twenty seconds after anything else.
- **A stream switches only before its first word.** After that the turn fails, because joining two
  half answers would be worse.
- **The stand-in is `qwen3.8-27b`.** Tried on real questions, `gpt-oss-120b` understood Sinhala well
  but could not write it: it produced broken text and then repeated an invisible character without
  end. Qwen wrote readable Sinhala and Tamil in under a second.
- **A Groq key is enough** to leave demo mode.

## Consequences

- One provider's billing or outage no longer stops the chat.
- Qwen makes some odd word choices in Sinhala. Its figures were right in the samples, but a native
  speaker should review it before real use.
