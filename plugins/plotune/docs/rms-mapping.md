# Plotune RMS mapping

Read this only when the workspace is Plotune RMS; other stores follow `data-contract.md`. The skills use the names of the portable data contract; this page says which RMS record and tool holds each one, and where RMS behaves differently. Tool names are those of the `plotune` MCP server.

## Which record goes where

| Data contract | In RMS |
|---|---|
| `products` | product tree: `products_list`, `products_create` |
| `requirements`, `requirement_revisions` | `requirements_create`, `requirements_revise`, `requirements_transition`; RMS keeps the history |
| `parent_requirement_ids` | `parents` on create, `hierarchy_set` later |
| `applicability` | `appliesTo` in `requirements_revise` |
| `actors`, `use_cases` | `actors_*`, `use_cases_*` |
| `traceability` | `traceability_add`, with a relation type from `traceability_types` |
| `test_cases`, `test_executions` | `test_cases_*`, `test_executions_create` |
| `verification`, `verification_runs` | not written: RMS computes them from attested links and executions (`verification_summary`, `verification_evaluate`) |
| `baselines`, `baseline_items` | `baselines_create`, `baselines_freeze` |
| `audit_log` | written by RMS from the `reason` of every change; read with `audit_list` |

RMS has no record for these. Do not claim to have saved one there:

| Data contract | What to do |
|---|---|
| `tasks` | use the project's issue tracker and link the issue or pull request (`fromKind: "github"`); without one, keep the list in the conversation and say it is not stored |
| `stakeholder_needs` | put the need in the requirement's `rationale` and its `sourceUrl` |
| `decisions` | the `reason` of the change that carries the decision out; designs that were rejected or put on hold go into a project document or issue, with the reason |
| `review_findings`, `change_requests`, `change_impacts` | report them to the user or put them in the project's issue tracker; read affected records with `requirements_impact` |
| `standards_profiles` | a document of the project, registered with `external_documents_create` |

## Many records at once

Use `requirements_batch_create`, `requirements_batch_transition`, `test_cases_batch_create` and `hierarchy_batch_set` instead of one call per record.

## Relation types

The workspace defines them, so read `traceability_types` before adding a link. The usual equivalents: an Actor `participates_in` a Use Case; a Use Case `describes` a requirement; a test case `verifies` a requirement (only in that direction); `depends_on` and `related_to` between requirements. Refinement of a requirement is parenthood, not a link.

## Revisions

A requirement has a record `revision`, which every edit advances, and a normative `rev`, which only a change of statement or criteria advances. `expectedRevision` and a test case's `requirementRevision` take the record `revision`. Reports and pull requests name the normative `rev`.

## Approval

- `settings_get` holds the project's rules. `selfApproval`: `allowed`; `flagged` (allowed, and the record is marked as approved by its author, so tell the user); `blocked` (someone else has to approve). `agentDecisions: "blocked"` means only a person decides, so submit for review and stop there.
- `processes_get` says which transitions the user's role may make.
- Within those rules the user's explicit request to approve, reject or freeze is enough, and so is a delegation for a stated scope (`requirements-governance`, rule 1). Without it, submit for review and ask.

## Test levels

RMS uses levels L1 to L6, and test cases and executions require them. Read `maturity_levels` for the product before you choose `minLevel`, `targetLevel`, `applicableLevels` or `maturityLevel`; the names and meanings there are the project's own.

## From test to verified

1. `test_cases_create`, pinned to the requirement's current record `revision`.
2. Make sure the case has a `verifies` link to the requirement (`traceability_list`).
3. `verification_attest` with `coverage: "Full"` on that link, only when the case exercises all criteria. `Partial` never counts.
4. `test_executions_create` with the real result. PASS needs `coverage: "Complete"`, an https `evidenceUrl`, `setup` and `buildCommit`. Say in `setup` whether it is a calculation, a simulation or a measurement, and who built the model. If the project has Files, save the evidence there with kind `evidence` (`files_put_content`, or `files_upload_start` for large files) and use its stable link.
5. Read the outcome with `verification_evaluate`.

## Baselines

`baselines_create` **freezes at once** unless you pass `state: "Draft"`, and a frozen baseline cannot be changed. Create a Draft, let the user check it, then `baselines_freeze`. Every requirement in it must be at its current Approved revision.
