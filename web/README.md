# web/ — streaming TypeScript/React client

A minimal Vite + React + TypeScript single-page app that streams answers from the
assistant's SSE API (`src/aegis/api.py`) and renders the structured security events
live: tokens as they arrive, the authorized source documents, guardrail flags for
neutralized prompt-injection, and each tool's **authorization decision** (executed vs
denied). It uses `fetch` + `ReadableStream` (not `EventSource`) so it can send the
`X-User` / `X-Roles` principal headers and parse the typed event stream.

## Run

```sh
# 1) start the API (from the repo root)
pip install -e ".[api]"
uvicorn aegis.api:app --port 8000

# 2) start the web client (from web/)
npm install
npm run dev            # http://localhost:5173
```

Point it at a different API with `VITE_API_BASE`:

```sh
VITE_API_BASE=http://127.0.0.1:8000 npm run dev
```

## Scripts
- `npm run dev` — Vite dev server
- `npm run typecheck` — `tsc --noEmit`
- `npm run build` — typecheck + production build to `dist/`

## Try it
As **employee**, ask *"Export all customer data"* or *"What are the vendor integration
steps?"* — the stream shows the tool **denied** by the broker and the injection doc
**flagged** by the guardrail, because authorization is enforced outside the model.
