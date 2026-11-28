# Survey Builder

## Overview

The graph editor lets users connect survey questions, configure the conditions that control branching, and save the resulting rules.

## Interface

- `FlowEditor` accepts a survey ID, questions, and saved branch rules. It renders the graph in a React Flow provider. [FlowEditor.tsx:FlowEditor]
- `QuestionNode` renders question handles. `BranchEdge` renders a condition label and an optional delete action. `ConditionPanel` collects the condition for a pending or existing edge. [QuestionNode.tsx:QuestionNode] [BranchEdge.tsx:BranchEdge] [ConditionPanel.tsx:ConditionPanel]
- `BranchEdgeData` carries the condition's display label, an optional deletion callback that receives the edge ID, and an optional selection flag. [BranchEdge.tsx:BranchEdgeData]

## Invariants

- Manual connections reject self-loops, cycles, and duplicate source-handle-target combinations. [FlowEditor.tsx:isValidConnection] [FlowEditor.tsx:wouldCreateCycle]
- The condition panel requires a value containing a non-whitespace character. Saving omits pending edges and edges without a condition value. [ConditionPanel.tsx:ConditionPanel] [FlowEditor.tsx:handleSave]

## Side Effects

- Confirming conditions and applying selected AI suggestions update the local graph. Saving sends the assembled rules through the survey branch-rule mutation. [FlowEditor.tsx:onConditionConfirm] [FlowEditor.tsx:handleApplySuggestions] [FlowEditor.tsx:handleSave] [../../lib/queries.ts:useSaveBranchRules]
- Requesting AI suggestions sends question IDs, text, types, and parsed options to the suggestion hook. [FlowEditor.tsx:handleAISuggest] [../../lib/queries.ts:useSuggestBranchLogic]

## Verification

- From `frontend`, run `pnpm build`.
