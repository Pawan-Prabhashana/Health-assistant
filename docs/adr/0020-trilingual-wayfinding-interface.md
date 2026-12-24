# 20. A trilingual wayfinding interface

- Status: Accepted
- Date: 2026-12-24

## Context

The previous design used a teal theme that clashed with the magenta Sahana logo, put a sign-up
form in front of every question, and showed patients developer controls such as "clear memory"
and "stream responses".

## Decision

- **The welcome screen is a hospital direction board**, in Sinhala, Tamil, and English, the way
  signs in Sri Lankan hospitals are written. Each sign asks a real question.
- **The type is Yaldevi**, drawn in Colombo for Sinhala and Latin together, with Catamaran for
  Tamil. Both are served by the app itself.
- **Colours come from the logo**: its magenta for actions and its shadow plum for the board. Red
  is used only for emergencies, and a crisis message uses a calm card instead.
- **Asking needs no account.** Sign-in appears when someone asks about a record, and the question
  is asked again once they are in.
- **"How this was answered"** opens the five parallel checks with their timings, in plain words.
  It replaces the raw trace and is hidden on urgent replies.
- **1990 is always one tap away** in the header.

## Consequences

- Every screen passes the axe WCAG 2.2 AA checks in light and dark, down to 320 pixels wide.
- The interface text itself is still English apart from the board. Full translation is the next
  step for real use.
