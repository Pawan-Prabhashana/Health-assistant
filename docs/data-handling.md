# Data handling

Sahana holds personal data under Sri Lanka's Personal Data Protection Act (No. 9 of 2022). The
decisions behind this page are [ADR 0006](adr/0006-pii-pdpa-handling.md),
[ADR 0017](adr/0017-verified-sign-in.md), and
[ADR 0018](adr/0018-safety-screen-and-shared-history.md).

## What is stored

| Data | Where | Why |
| --- | --- | --- |
| Phone number | `patients.phone` | Sign-in |
| Name, patient ID, status | `patients` | Shown to the patient |
| Appointments | `appointments` | Shown to the patient |
| Conversations and summaries | `sessions`, `messages` | Shown to their owner, and used as context |
| Sign-in codes | `sign_in_codes` | Salted hash only, valid for five minutes |

Handbook answers are cached without any link to who asked. A question that contains a phone number,
patient ID, or name introduction is never cached.

## What leaves the system

- **Model providers** receive the question and recent messages. A reply that held a patient's record
  is replaced by a placeholder first, so records are never sent. Patients can still type personal
  things into a question themselves.
- **Tavily** receives the question when web search runs.
- **The SMS gateway** receives the phone number and code.
- In demo mode, nothing leaves.

## Who can see what

A patient sees only their own record and conversations. A guest sees only conversations from the same
browser. There is no staff view and no endpoint that lists patients. Someone else's conversation is
reported as missing.

## Logs

Phone numbers and names are masked by a log processor, and message text is never logged. Pass personal
values as fields (`logger.info("event", phone=...)`), never inside the message, or they cannot be
masked.

## Erasure

"Delete my data", or `DELETE /patients/me`, removes the patient, appointments, conversations, and
messages in one transaction. There is no soft delete. Sessions on other devices stop working at once.
Backups are the operator's to manage.

These rules are covered by `tests/test_access_control.py`, `tests/test_auth.py`,
`tests/test_logging_redaction.py`, and `test_no_patient_record_ever_reaches_a_model` in
`tests/test_chat_api.py`.
