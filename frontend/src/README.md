# Frontend Source

## Overview

The browser app connects survey management, field interviews, and public collection to the backend through an API client and shared query hooks.

## Interface

- The React entry point mounts the router and query provider. The generated route tree registers the login, admin, enumerator, and public survey entries. [main.tsx:router] [main.tsx:queryClient] [routeTree.gen.ts:routeTree]
- Portal shells and screens are indexed in the [route contracts](./routes/README.md).
- Shared controls and survey editing are indexed in the [component contracts](./components/README.md).
- Transport, schemas, query hooks, and the interview state machine are described in the [frontend library contract](./lib/README.md).

## Invariants

- The browser entry point expects an element with the ID `root` and supplies one query client around the router. Unmatched routes use the shared `NotFound` component. [main.tsx:createRoot] [main.tsx:queryClient] [main.tsx:router]

## Side Effects

- Startup imports the global stylesheet and mounts the application into the browser document. [main.tsx:index.css] [main.tsx:createRoot]

## Verification

- From `frontend`, run `pnpm build`.
