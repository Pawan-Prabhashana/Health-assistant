# 17. Verified sign-in

- Status: Accepted
- Date: 2026-12-24

## Context

ADR 0005 used the phone number as identity, and requests carried it in the body or URL.
A phone number is not a secret. Anyone who knew one could read that patient's record and
conversations, rename them, or erase them. Running the finished system and sending those
requests confirmed all of it.

## Decision

- **A phone number must be proven.** `POST /auth/code` sends a six-digit code and
  `POST /auth/verify` exchanges it for a session. A code lasts five minutes, works once,
  is stored as a salted hash, and dies after five wrong guesses. The guess is counted and
  committed before the code is compared, so a failed request cannot undo the count.
- **The session is an HttpOnly, SameSite=Strict cookie** holding a signed token. Scripts in
  the page cannot read it, and other sites cannot make the browser send it.
- **No endpoint accepts an identity.** Patients are `/patients/me`. Threads are looked up by
  id and owner together, so someone else's thread is a 404, the same as one that never
  existed.
- **Guests are allowed** to ask general questions. They get an anonymous session, never see
  records, and keep their conversation if they sign in.
- **SMS goes through a webhook**, so any gateway can be used. Demo delivery shows the code on
  screen and the app refuses to start with it in production, or with a weak secret.

## Consequences

- Reading a record needs the patient's phone in hand, not only its number.
- A deployment must supply an SMS gateway and a signing secret.
- Tokens cannot be revoked one by one. They last twelve hours, and erasing an account makes
  its tokens useless at once because the patient row is checked on every read.
- A phone number that is recycled by the operator would give its new owner access. A hospital
  should add a second factor, such as date of birth, before going live.
