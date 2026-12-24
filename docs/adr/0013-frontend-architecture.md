# 13. Frontend architecture

- Status: Accepted
- Date: 2026-08-30

## Context

The web client shows streamed replies, patient records, and sources. It must stay in
step with the API without anyone copying types by hand, and it must work with a
keyboard, a screen reader, and a small phone.

## Decision

- **Types come from the API.** `openapi.json` is generated from the Pydantic models and
  `schema.d.ts` from that. CI fails when the snapshot is out of date, and a changed field
  becomes a TypeScript error.
- **Streaming uses `fetch`, not `EventSource`.** The stream endpoint takes a POST body,
  which `EventSource` cannot send. The parser handles frames split at any byte, which
  matters for Sinhala and Tamil because one character spans three bytes.
- **Server state lives in TanStack Query** and the little client state (open conversation,
  open dialog, theme) in Zustand. There is no router: the open conversation is in the URL
  hash.
- **CSS Modules over design tokens**, with no component library.
- **Replies render as React text.** A small parser turns paragraphs, lists, and bold into
  elements. Nothing is inserted as HTML, so a reply cannot carry a script.

## Consequences

- A breaking API change fails the build instead of failing in a browser.
- The Markdown subset is deliberately small. Tables or links in a reply show as text.
- Tests run the whole app against a mocked API rather than testing components one by one.
