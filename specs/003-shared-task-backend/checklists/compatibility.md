# Compatibility Checklist: Shared Task Backend

**Purpose**: Assess whether cross-interface compatibility, assignment, recurrence, completion, and deployment requirements are clear, complete, consistent, and measurable.
**Created**: 2026-12-30
**Feature**: [spec.md](../spec.md)

**Note**: This checklist evaluates the quality of the requirements, not whether an implementation passes tests.

## Requirement Completeness

- [ ] CHK001 - Are all eight current assistant capabilities explicitly mapped to reusable operations, with the panel's ability to call them distinguished from a requirement to build a panel view for every operation? [Completeness, Spec §FR-003–FR-005, §SC-001]
- [ ] CHK002 - Is the boundary between shared domain outcomes and interface-specific translation, formatting, and assistant safeguards clearly specified? [Completeness, Spec §FR-004–FR-006]
- [ ] CHK003 - Are the compatibility obligations for both public interfaces explicit, including which service names, request/action forms, response behavior, and assistant scripts must remain supported? [Completeness, Spec §FR-012–FR-013, §FR-017]
- [ ] CHK004 - Are the objects and callers included in retirement scope identified, including duplicate modules, service providers, package imports, tests, deployment references, and documentation? [Completeness, Spec §FR-001, §FR-014, §FR-020]
- [ ] CHK005 - Are the authoritative database path, explicit path-propagation requirement, and prohibition on moving, recreating, or migrating production data stated consistently for both adapters and deployment? [Completeness, Spec §FR-015, §FR-017, Plan §Technical Context]

## Requirement Clarity

- [ ] CHK006 - Is “same outcome” defined in terms of task fields, assignment, schedule, persisted completion state, and errors, while allowing only the stated interface-specific response-format differences? [Clarity, Spec §User Story 1, §FR-004, §FR-006]
- [ ] CHK007 - Are personal due-list rules precise about individual visibility, shared-task visibility exactly once per member, unassigned-task omission, and the independence of household-management access? [Clarity, Spec §FR-009, §SC-003]
- [ ] CHK008 - Are assignment requirements clear about selecting a current member by readable name, clearing individual assignees for shared/unassigned scope, and handling assignments to unknown or no-longer-current members? [Clarity, Spec §FR-008, §Edge Cases]
- [ ] CHK009 - Are the calendar basis and time-zone assumptions for due dates, recurrence windows, and completion-relative scheduling explicit enough to produce a single unambiguous date outcome? [Clarity, Spec §FR-010, §Key Entities, Plan §Design Decisions]

## Requirement Consistency

- [ ] CHK010 - Do the named service contracts, reusable-operation inventory, panel capabilities, and assistant capabilities agree on the preserved public surface? [Consistency, Spec §FR-003–FR-005, §FR-013, §SC-001]
- [ ] CHK011 - Are assignment scope and readable-name requirements consistent across task creation, updates, due retrieval, and user-facing task/history results? [Consistency, Spec §FR-008–FR-011, §FR-012]
- [ ] CHK012 - Do completion requirements consistently define repeat/concurrent outcomes, including reporting an already-completed occurrence and preserving its original timestamp and actor? [Consistency, Spec §User Story 3, §FR-011, §Edge Cases]
- [ ] CHK013 - Are compatibility requirements consistent with the requirement to retire duplicate providers only after callers are migrated and replacement contracts and rollback are ready? [Consistency, Spec §User Story 4, §FR-014, §FR-020, §SC-007]

## Acceptance Criteria Quality

- [ ] CHK014 - Do cross-interface acceptance criteria define measurable comparison points for valid and invalid operations, persisted outcomes, and atomic rejection of invalid assignment or schedule requests? [Acceptance Criteria, Spec §User Story 1, §FR-016, §SC-002]
- [ ] CHK015 - Are assignment acceptance criteria measurable for all three scopes, visibility to multiple members, shared-task labeling, and completion attribution? [Acceptance Criteria, Spec §User Story 2, §SC-003, §SC-008]
- [ ] CHK016 - Are recurrence acceptance criteria measurable for every supported pattern, successive eligible dates, inclusive windows and end dates, expiry, and advancement after an expired window? [Acceptance Criteria, Spec §User Story 3, §FR-010, §SC-004]
- [ ] CHK017 - Are compatibility and retirement gates objectively stated, including what must be inventoried, what must remain available, and what evidence permits duplicate-provider cleanup? [Acceptance Criteria, Spec §FR-001, §FR-014, §FR-020, §SC-007]

## Scenario Coverage

- [ ] CHK018 - Are primary and alternate requirements complete for search/list, creation, due retrieval, completion, update, deletion, and history across the two interfaces? [Coverage, Spec §User Story 1, §User Story 4, §FR-003, §FR-012]
- [ ] CHK019 - Are exception requirements defined for absent or non-member callers, untrusted identity parameters, unknown assignees, conflicting schedules, and validation failures without partial changes? [Coverage, Spec §Edge Cases, §FR-007–FR-008]
- [ ] CHK020 - Are rollout scenarios covered for remaining legacy callers, stale service providers, and a deployment whose default database path differs from the authoritative configured path? [Coverage, Spec §User Story 4, §Edge Cases, §FR-014–FR-017, §FR-020]

## Edge Case Coverage

- [ ] CHK021 - Do recurrence requirements resolve inclusive end dates, missing calendar dates or ordinals, periods with no matching dates, and window-boundary eligibility without contradictory outcomes? [Edge Case, Spec §FR-010, §User Story 3, §SC-004]
- [ ] CHK022 - Are successful completion-relative advancement and advancement after an expired incomplete window specified as distinct cases, including the anchor date for each? [Ambiguity, Spec §FR-010, §User Story 3, Plan §Design Decisions]
- [ ] CHK023 - Are legacy completion records with no known actor assigned an explicit, consistent user-facing attribution outcome? [Edge Case, Gap, Spec §FR-011, Contract §Assignment and occurrence invariants]
- [ ] CHK024 - Are failure, rollback, and retry boundaries stated for the staged service replacement, including restoration of prior service files without changing the database? [Edge Case, Gap, Spec §FR-014, §FR-020, Plan §Design Decisions]

## Non-Functional Requirements

- [ ] CHK025 - Do privacy requirements specify where internal Home Assistant identifiers may be used and where they must be excluded, including task/history results and diagnostic or error output? [Completeness, Spec §FR-007, §FR-011, Plan §Constitution Check]
- [ ] CHK026 - Are isolation and production-data safety requirements explicit for all database-related acceptance evidence, including use of temporary databases and protection of the configured production file? [Completeness, Spec §FR-015–FR-016, §SC-005]

## Dependencies & Assumptions

- [ ] CHK027 - Are the existing panel and assistant contracts and Features 001/002 identified as authoritative dependencies, with the permitted scope of any compatibility change bounded? [Dependency, Spec §FR-012–FR-013, §FR-019, §Assumptions]
- [ ] CHK028 - Is the meaning of “existing supported recurrence data” defined or traceable to a named contract/source so compatibility can be assessed without guessing which legacy rules are in scope? [Assumption, Spec §FR-010, §Assumptions]

## Ambiguities & Conflicts

- [ ] CHK029 - Are the requirements explicit about whether identity and authorization privacy applies only to user-facing results or also to logs, diagnostics, and error details? [Ambiguity, Spec §FR-007, §FR-011, Plan §Constitution Check]
- [ ] CHK030 - Are due-list visibility and household task-management visibility clearly distinguished wherever the requirements describe shared or unassigned tasks? [Ambiguity, Spec §FR-008–FR-009, §User Story 2]

## Notes

- Mark an item complete only after the referenced requirements have been reviewed or clarified; completion does not certify implementation behavior.
- Add findings inline and link them to the relevant requirement or clarification.
