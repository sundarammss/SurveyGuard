# Layout Components

## Overview

Shared shell components provide portal navigation, page headers, and anonymization job status.

## Interface

- `Sidebar` renders role-based links, highlights the current section on nested routes, and provides account details and sign-out controls. The desktop sidebar can collapse to an icon rail. On smaller screens, **Open navigation** opens a drawer that closes on link selection, outside interaction, or Escape. [Sidebar.tsx:Sidebar] [Sidebar.tsx:SidebarContent] [Header.tsx:Header]
- `SidebarProvider` supplies the desktop collapse state, a toggle, and a setter through `useSidebar`. [SidebarContext.tsx:SidebarProvider] [SidebarContext.tsx:useSidebar]
- `Header` renders a sticky page title, an optional kicker, and caller-supplied actions. On narrow screens, actions sit below the title. `PageContainer` adjusts page padding to the available width. [Header.tsx:Header] [PageContainer.tsx:PageContainer]
- `JobNotificationPanel` displays anonymization runs and Redis queue information. [JobNotificationPanel.tsx:JobNotificationPanel]

## Invariants

- `useSidebar` requires a `SidebarProvider` ancestor. Both `Header` and `Sidebar` use that hook. [SidebarContext.tsx:useSidebar] [Header.tsx:Header] [Sidebar.tsx:Sidebar]
- The job panel and its queries are enabled for users with the `admin` or `organization` role. The active count includes `queued` and `running` runs. [JobNotificationPanel.tsx:JobNotificationPanel]

## Side Effects

- The sidebar provider reads and writes the browser's `sidebar_collapsed` storage key. The sign-out control invokes the logout mutation. [SidebarContext.tsx:SidebarProvider] [Sidebar.tsx:Sidebar]
- The job panel polls through the anonymization and Redis query hooks and closes on outside mouse clicks. [JobNotificationPanel.tsx:JobNotificationPanel] [../../lib/queries.ts:useAllAnonymizationRuns] [../../lib/queries.ts:useRedisQueueInspector]

## Verification

- From `frontend`, run `pnpm build`.
