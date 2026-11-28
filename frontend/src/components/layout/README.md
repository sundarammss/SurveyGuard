# Layout Components

## Overview

Shared shell components provide portal navigation, page headers, and anonymization job status.

## Interface

- `Sidebar` renders role-based links, account details, and sign-out controls. [Sidebar.tsx:Sidebar]
- `SidebarProvider` supplies collapse state, a toggle, and a setter through `useSidebar`. [SidebarContext.tsx:SidebarProvider] [SidebarContext.tsx:useSidebar]
- `Header` renders a page title, an optional kicker, and caller-supplied actions. `PageContainer` wraps page content. [Header.tsx:Header] [PageContainer.tsx:PageContainer]
- `JobNotificationPanel` displays anonymization runs and Redis queue information. [JobNotificationPanel.tsx:JobNotificationPanel]

## Invariants

- `useSidebar` requires a `SidebarProvider` ancestor. Both `Header` and `Sidebar` use that hook. [SidebarContext.tsx:useSidebar] [Header.tsx:Header] [Sidebar.tsx:Sidebar]
- The job panel and its queries are enabled for users with the `admin` or `organization` role. The active count includes `queued` and `running` runs. [JobNotificationPanel.tsx:JobNotificationPanel]

## Side Effects

- The sidebar provider reads and writes the browser's `sidebar_collapsed` storage key. The sign-out control invokes the logout mutation. [SidebarContext.tsx:SidebarProvider] [Sidebar.tsx:Sidebar]
- The job panel polls through the anonymization and Redis query hooks and closes on outside mouse clicks. [JobNotificationPanel.tsx:JobNotificationPanel] [../../lib/queries.ts:useAllAnonymizationRuns] [../../lib/queries.ts:useRedisQueueInspector]

## Verification

- From `frontend`, run `pnpm build`.
