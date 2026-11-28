# UI Components

## Overview

Reusable controls and feedback components give routes a consistent interface.

## Interface

- `Button`, `Input`, and `Select` forward refs to their native controls. [Button.tsx:Button] [Input.tsx:Input] [Select.tsx:Select]
- `Card`, `EmptyState`, `LoadingSpinner`, `Badge`, and `StatusBadge` render content containers, feedback, and status labels. [Card.tsx:Card] [EmptyState.tsx:EmptyState] [LoadingSpinner.tsx:LoadingSpinner] [Badge.tsx:Badge] [StatusBadge.tsx:StatusBadge]
- `Table` accepts column definitions, row data, and a row key extractor. `Tabs` accepts the active tab and a change callback. [Table.tsx:Table] [Tabs.tsx:Tabs]
- `Modal` accepts an open flag and a close callback. `ToastProvider` gives descendants a notification API through `useToast`. [Modal.tsx:Modal] [Toast.tsx:ToastProvider] [Toast.tsx:useToast]
- `ToastType` accepts `success` and `error`. [Toast.tsx:ToastType]
- `NotFound` renders the fallback page. `ExportPngButton` exports a referenced element as a PNG. [NotFound.tsx:NotFound] [ExportPngButton.tsx:ExportPngButton]

## Invariants

- `useToast` requires a `ToastProvider` ancestor. [Toast.tsx:useToast]
- `StatusBadge` recognizes `pending`, `reviewed`, `confirmed_fraud`, and `dismissed`. [StatusBadge.tsx:statusConfig]
- Table cells use a column's renderer when supplied and otherwise read the property named by the column key. [Table.tsx:Table]

## Side Effects

- Opening a modal sets the body overflow to `hidden`. Closing or unmounting it clears that inline style. [Modal.tsx:Modal]
- The toast provider updates its notification list and schedules dismissal after five seconds. [Toast.tsx:ToastProvider] [Toast.tsx:DISMISS_AFTER_MS]
- The PNG control generates an image and triggers a browser download. [ExportPngButton.tsx:ExportPngButton]

## Verification

- From `frontend`, run `pnpm build`.
