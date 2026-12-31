# Compatibility Checklist: Shared Task Backend

**Purpose**: Assess whether cross-interface compatibility, assignment, recurrence, completion, and deployment requirements are clear, complete, consistent, and measurable.
**Created**: 2026-12-30
**Feature**: [spec.md](../spec.md)

**Note**: This checklist evaluates the quality of the requirements, not whether an implementation passes tests.

## Requirement Completeness

- [X] CHK001 - Are all eight existing assistant capabilities and the new skip capability explicitly mapped to reusable operations, with the panel's ability to call them distinguished from a requirement to build a panel view for every operation? [Completeness, Spec §FR-003–FR-005, §SC-001]
- [X] CHK002 - Is the boundary between shared domain outcomes and interface-specific translation, formatting, and assistant safeguards clearly specified? [Completeness, Spec §FR-004–FR-006]
- [X] CHK003 - Are the compatibility obligations for both public interfaces explicit, including which service names, request/action forms, response behavior, assistant scripts, and new skip operation must remain supported? [Completeness, Spec §FR-012–FR-013, §FR-017, §FR-022]
- [X] CHK004 - Are the objects and callers included in retirement scope identified, including duplicate modules, service providers, package imports, tests, deployment references, and documentation? [Completeness, Spec §FR-001, §FR-014, §FR-020]
- [X] CHK005 - Are the authoritative database path, explicit path-propagation requirement, and prohibition on moving, recreating, or migrating production data stated consistently for both adapters and deployment? [Completeness, Spec §FR-015, §FR-017, Plan §Technical Context]

## Requirement Clarity

- [X] CHK006 - Is “same outcome” defined in terms of task fields, assignment, schedule, persisted completion state, and errors, while allowing only the stated interface-specific response-format differences? [Clarity, Spec §User Story 1, §FR-004, §FR-006]
- [X] CHK007 - Are personal due-list rules precise about individual visibility, shared-task visibility exactly once per member, unassigned-task omission, and the independence of household-management access? [Clarity, Spec §FR-009, §SC-003]
- [X] CHK008 - Are assignment requirements clear about selecting a current member by readable name, clearing individual assignees for shared/unassigned scope, and handling assignments to unknown or no-longer-current members? [Clarity, Spec §FR-008, §Edge Cases]
- [X] CHK009 - Are the calendar basis and time-zone assumptions for due dates, recurrence windows, and completion-relative scheduling explicit enough to produce a single unambiguous date outcome? [Clarity, Spec §FR-010, §Key Entities, Plan §Design Decisions]

## Requirement Consistency

- [X] CHK010 - Do the named service contracts, reusable-operation inventory, panel capabilities, and assistant capabilities agree on the preserved public surface? [Consistency, Spec §FR-003–FR-005, §FR-013, §SC-001]
- [X] CHK011 - Are assignment scope and readable-name requirements consistent across task creation, updates, due retrieval, and user-facing task/history results? [Consistency, Spec §FR-008–FR-011, §FR-012]
- [X] CHK012 - Do completion requirements consistently define repeat/concurrent outcomes, including reporting an already-completed occurrence and preserving its original timestamp and actor? [Consistency, Spec §User Story 3, §FR-011, §Edge Cases]
- [X] CHK013 - Are compatibility requirements consistent with the requirement to retire duplicate providers only after callers are migrated and replacement contracts and rollback are ready? [Consistency, Spec §User Story 4, §FR-014, §FR-020, §SC-007]

## Acceptance Criteria Quality

- [X] CHK014 - Do cross-interface acceptance criteria define measurable comparison points for valid and invalid operations, persisted outcomes, and atomic rejection of invalid assignment or schedule requests? [Acceptance Criteria, Spec §User Story 1, §FR-016, §SC-002]
- [X] CHK015 - Are assignment acceptance criteria measurable for all three scopes, visibility to multiple members, shared-task labeling, and completion attribution? [Acceptance Criteria, Spec §User Story 2, §SC-003, §SC-008]
- [X] CHK016 - Are recurrence acceptance criteria measurable for every supported pattern, successive eligible dates, inclusive windows and end dates, overdue retention, explicit skip, and advancement after resolution? [Acceptance Criteria, Spec §User Story 3, §FR-010, §FR-022–FR-024, §SC-004]
- [X] CHK017 - Are compatibility and retirement gates objectively stated, including what must be inventoried, what must remain available, and what evidence permits duplicate-provider cleanup? [Acceptance Criteria, Spec §FR-001, §FR-014, §FR-020, §SC-007]

## Scenario Coverage

- [X] CHK018 - Are primary and alternate requirements complete for search/list, creation, due retrieval, completion, skip, update, deletion, and history across the two interfaces? [Coverage, Spec §User Story 1, §User Story 3, §User Story 4, §FR-003, §FR-012, §FR-022]
- [X] CHK019 - Are exception requirements defined for absent or non-member callers, untrusted identity parameters, unknown assignees, invalid skips, conflicting schedules, and validation failures without partial changes? [Coverage, Spec §Edge Cases, §FR-007–FR-008, §FR-022]
- [X] CHK020 - Are rollout scenarios covered for remaining legacy callers, stale service providers, and a deployment whose default database path differs from the authoritative configured path? [Coverage, Spec §User Story 4, §Edge Cases, §FR-014–FR-017, §FR-020]

## Edge Case Coverage

- [X] CHK021 - Do recurrence requirements resolve inclusive end dates, missing calendar dates or ordinals, periods with no matching dates, overdue windows, and a still-actionable final occurrence after `until` without contradictory outcomes? [Edge Case, Spec §FR-010, §User Story 3, §SC-004]
- [X] CHK022 - Are completion-relative advancement after completion and skip specified with distinct but consistent action-date anchors, including nearest-weekend selection and tie behavior? [Ambiguity, Spec §FR-022–FR-024, §User Story 3, Plan §Design Decisions]
- [X] CHK023 - Are legacy completion records with no known actor assigned an explicit, consistent user-facing attribution outcome? [Edge Case, Gap, Spec §FR-011, Contract §Assignment and occurrence invariants]
- [X] CHK024 - Are failure, rollback, and retry boundaries stated for the staged service replacement, including restoration of prior service files without changing the database? [Edge Case, Gap, Spec §FR-014, §FR-020, Plan §Design Decisions]

## Non-Functional Requirements

- [X] CHK025 - Do privacy requirements specify where internal Home Assistant identifiers may be used and where they must be excluded, including task, skip/history results, and diagnostic or error output? [Completeness, Spec §FR-007, §FR-011, §FR-022, Plan §Constitution Check]
- [X] CHK026 - Are isolation and production-data safety requirements explicit for all database-related acceptance evidence, including use of temporary databases and protection of the configured production file? [Completeness, Spec §FR-015–FR-016, §SC-005]

## Dependencies & Assumptions

- [X] CHK027 - Are the existing panel and assistant contracts and Features 001/002 identified as authoritative dependencies, with the permitted scope of any compatibility change bounded? [Dependency, Spec §FR-012–FR-013, §FR-019, §Assumptions]
- [X] CHK028 - Is the meaning of “existing supported recurrence data” defined or traceable to a named contract/source so compatibility can be assessed without guessing which legacy rules are in scope? [Assumption, Spec §FR-010, §Assumptions]

## Ambiguities & Conflicts

- [X] CHK029 - Are the requirements explicit about whether identity and authorization privacy applies only to user-facing results or also to logs, diagnostics, and error details? [Ambiguity, Spec §FR-007, §FR-011, Plan §Constitution Check]
- [X] CHK030 - Are due-list visibility and household task-management visibility clearly distinguished wherever the requirements describe shared or unassigned tasks? [Ambiguity, Spec §FR-008–FR-009, §User Story 2]
- [X] CHK031 - Is an incomplete recurrence occurrence explicitly retained as open/overdue after its window, with later dates unable to replace it or create concurrent unresolved occurrences? [Clarity, Spec §FR-010, §User Story 3]
- [X] CHK032 - Is skip available through both service surfaces, authenticated, persisted, and defined to skip fixed-schedule backlog after the action date? [Completeness, Spec §FR-022–FR-023, Contract §Skip service contract]
- [X] CHK033 - Are the after-completion weekend anchor examples and equal-distance tie outcome concrete enough to produce one next date? [Clarity, Spec §FR-024, §User Story 3]

## Notes

- Mark an item complete only after the referenced requirements have been reviewed or clarified; completion does not certify implementation behavior.
- Add findings inline and link them to the relevant requirement or clarification.
