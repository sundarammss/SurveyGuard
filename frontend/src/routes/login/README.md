# Login Portals

## Overview

The login routes let users choose a role-specific portal and sign in with email and password.

## Interface

- The `/login/` index offers links to the administrator, organization, and enumerator portals and accepts a one-time workspace invitation code to create an account. [index.tsx:Route] [index.tsx:LoginPortalSelector]
- `/login/admin` and `/login/organization` send users with the matching role to `/admin`. `/login/enumerator` sends enumerators to `/enumerator`. [admin.tsx:Route] [admin.tsx:AdminLogin] [organization.tsx:Route] [organization.tsx:OrganizationLogin] [enumerator.tsx:Route] [enumerator.tsx:EnumeratorLogin]

## Invariants

- Each form uses the shared login schema, which requires a valid email address and a nonempty password. Each portal checks for its specific role in both the existing session and a successful login response. [admin.tsx:AdminLogin] [organization.tsx:OrganizationLogin] [enumerator.tsx:EnumeratorLogin] [../../lib/schemas.ts:loginSchema]

## Side Effects

- The forms invoke the login mutation. An existing session or a successful login response with the wrong role triggers logout. [admin.tsx:AdminLogin] [organization.tsx:OrganizationLogin] [enumerator.tsx:EnumeratorLogin] [../../lib/queries.ts:useLogin] [../../lib/queries.ts:useLogout]

## Verification

- From `frontend`, run `pnpm build`.
