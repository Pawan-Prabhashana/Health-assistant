# Sahana web

React client for the Sahana API.

```bash
npm ci
npm run dev      # http://localhost:3000, forwards /api to http://localhost:8000
npm test
npm run build
```

```text
src/api/       typed client, streaming, queries (schema.d.ts is generated)
src/chat/      welcome board, conversation, replies, composer
src/account/   sign-in and account
src/shell/     side panel, header, about
src/ui/        buttons, dialog, fields, icons
src/styles/    design tokens and base styles
```

`npm run gen:api` rebuilds the API types from `openapi.json`. Fonts are Yaldevi and Catamaran, both
under the SIL Open Font License, bundled with the app.
