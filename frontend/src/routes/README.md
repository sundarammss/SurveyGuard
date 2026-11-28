# Frontend Routes

## Overview

File routes define the portal shells, role-based navigation, and the public survey entry.

## Interface

- The root route renders an outlet under the shared `ToastProvider`. The `/` route forwards users to their portal. [__root.tsx:Route] [__root.tsx:RootComponent] [index.tsx:Route] [index.tsx:Index]
- `/admin` and `/enumerator` render their outlets inside sidebar layouts. `/login` supplies the shared sign-in layout. [admin.tsx:Route] [admin.tsx:AdminLayoutContent] [enumerator.tsx:Route] [enumerator.tsx:EnumeratorLayoutContent] [login.tsx:Route] [login.tsx:LoginLayout]
- Dashboard, survey management, fraud review, anonymization, datasets, and analytics are described in the [admin route contract](./admin/README.md).
- The field dashboard and interview flow are described in the [enumerator route contract](./enumerator/README.md).
- The role picker and credential forms are described in the [login route contract](./login/README.md).
- The collector link is described in the [public route index](./public/README.md).

## Invariants

- The admin layout admits `admin` and `organization` users. The enumerator layout admits `enumerator` users. [admin.tsx:AdminLayout] [enumerator.tsx:EnumeratorLayout]
- The home route selects `/login` for an absent user, `/admin` for admin or organization users, and `/enumerator` for the remaining role. [index.tsx:Index] [../lib/schemas.ts:userSchema]

## Side Effects

- The root component requests the current user through a shared query. The enumerator layout uses browser navigation to send signed-out users to `/login` and other roles to `/admin`. [__root.tsx:RootComponent] [../lib/queries.ts:useCurrentUser] [enumerator.tsx:EnumeratorLayout]

## Verification

- From `frontend`, run `pnpm build`.
