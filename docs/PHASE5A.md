# Phase 5A: capacity-aware allocation

Status: the initial allocation and decision history release is deployed. This increment adds preferred teammates, explicit rescheduling and proposed deadline changes. Automated evaluation uses representative team data. An evaluation with a real team's workloads remains a field-validation step.

## What a delivery lead can do

Open **Team allocation**, choose up to 40 project tasks and a 1–62 day window, then compare upper- and lower-effort scenarios. Each recommendation shows a teammate, working dates, timezone, daily effort, candidate alternatives and reasons for rejection. No model call is required; the feature works with reviewed estimates even when AI is disabled.

For example, a frontend task needs 12–16 hours. X has four hours left after another project's work; Y has 40. If both have the required skills and role, the upper-effort scenario proposes Y and explains X's shortfall. A prerequisite that cannot be scheduled still blocks that task.

An admin can record a rationale and approve the feasible upper-effort rows in one batch. SprintSide writes the assignees and daily reservations together and records a staffing decision. Existing deadlines still constrain scheduling. Scheduled start and finish dates are stored with the approved allocation.

Use **Project decisions** in the same tab to record a scope, staffing, schedule or technical choice. The entry keeps the reason, author, time, affected tasks and an optional published-plan link. For example, record “Defer payments” with the reason “The first launch uses invoices.” That decision becomes project history. Phase 6 will compare later requests with the approved plan and propose a reviewable revision.

```mermaid
flowchart LR
    T[Selected tasks and effort ranges] --> S[Deterministic scenario builder]
    C[Skills, calendar and leave] --> S
    W[Cross-project work and reservations] --> S
    D[Dependencies and task deadlines] --> S
    S --> P[Owner and date preview with alternatives]
    P --> R[Lead reviews constraints]
    R --> A[Admin approves within current capacity]
    A --> H[Board assignments, reservations and decision history]
```

## Scheduling rules

- Match the declared delivery role and every required skill using trimmed, case-insensitive equality. There is no semantic skill inference or employee score. Viewers are excluded as proposed assignees; workspace members can inspect previews under the existing workspace-wide project access model.
- Missing calendars, missing estimates on assigned unfinished work, or estimates older than seven days prevent a confident recommendation for that member. Selected tasks also need a fresh estimate and at least a required role or skill.
- Deduct leave and all reservations within the window. Hold unfinished assigned work at its upper estimate. Task reservations cover the corresponding task first, then manual project reservations cover the remaining workload in that project. Excess reservations stay busy.
- Unassigned tasks outside the selection are reported as unstaf\ufefffed work. Their eventual staffing is not invented or deducted from an arbitrary person. Named owners, existing assignments, in-progress work and completed tasks remain unchanged.
- Schedule prerequisites first, then priority and stable task ID. Each new task consumes the simulated remaining daily capacity. Choose the eligible candidate with the earliest completion boundary, with stable tie-breaking. This is a bounded greedy heuristic, not an optimizer; failure to find a fit is not proof no better arrangement exists.
- A dependent task starts only on a local calendar day whose UTC start is after the predecessor's final local day ends. This is conservative for different timezones and does not assume same-day handoffs. An unfinished prerequisite outside the preview has no inferred completion date and blocks dependent work.
- Respect existing ISO `YYYY-MM-DD` deadlines and the selected end date. Ambiguous deadline wording needs clarification. Dates refer to member-local calendar days; working hours are daily budgets, not hour-by-hour availability. No exact meeting times or intraday guarantees are inferred.
- Recalculate lower- and upper-effort scenarios independently. They can recommend different people. Neither scenario is a probability, an approved deadline or a reservation.

The API bounds input to 40 selected tasks, 2,000 workspace tasks, 20,000 window reservations and 62 days. It uses existing authentication, CSRF, tenant checks and request limits. Previews include task titles only from the selected project.

Approval recomputes the proposal under the workspace write lock. The preview token covers the upper scenario, the date window and selected task details. A changed recommendation or selected task requires a fresh comparison. A repeated request ID with the same actor and payload returns the original decision. Migration `0005_allocation` creates the decision log and reservation ledger.

Completing or deleting a task, manually changing its assignee or deadline, or removing the assignee from the workspace releases its active reservations. The original decision stays in history. Calendar or estimate changes can expose overbooking or unfinished work; existing commitments stay visible for lead review.

## Comparing and revising allocations

For each selected task, choose a preferred teammate to compare a specific alternative. Every eligibility and capacity constraint still applies. Compare reduced scope by selecting fewer tasks, or change the planning window and proposed deadline to compare later delivery.

For work in To Do, select **Review a new allocation for this task** to release its old allocation within the simulation. Include its unfinished dependents in the same review. Started work requires a separate progress review. When rescheduling or changing deadlines, every selected task must fit before approval.

Approval replaces task reservations, records the previous assignment and dates, and commits the new schedule atomically. A stale preview is rejected. History retains the rationale and old schedule.
