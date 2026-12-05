# Frontend Components

## Overview

Routes compose shared layouts and controls with the survey branch editor.

## Subdirectories & Boundaries

- Page shells, role-based navigation, and job status are in the [layout component contract](./layout/README.md).
- Form controls, tables, dialogs, and feedback are in the [UI component contract](./ui/README.md).
- Question nodes, conditional edges, and rule persistence are in the [survey builder contract](./survey-builder/README.md).

## Interface

- `WorkspacePanel` provides workspace creation and member invitations on the Operations dashboard. [WorkspacePanel.tsx:WorkspacePanel]
- `AnonymizationRunStepper` renders the queue, anonymization, and results stages for the selected survey run. [AnonymizationRunStepper.tsx:AnonymizationRunStepper]
- `ReleaseActions` checks export eligibility, requests independent approval, and offers approved CSV/JSON downloads. [ReleaseActions.tsx:ReleaseActions]

- `SyncPanel` shows the current enumerator’s retained interviews, retry errors, and manual sync. `RedactionReview` provides paginated original/processed comparisons and audited masking, flagging, review, and exclusion actions inside export controls. [SyncPanel.tsx:SyncPanel] [RedactionReview.tsx:RedactionReview]
