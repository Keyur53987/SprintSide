# Phase 6 delivery monitoring and controlled revisions

The first increment introduces a reviewable change to an existing published task. It records the request, linked project decisions, current task and estimate, dependent tasks and capacity affected by approval. A lead records client scope acceptance before internal approval applies the change. Stale proposals require a fresh review.

Status: this increment is on a review branch. It has not been released.

## Using the first increment

Open a published plan in **Delivery planner**, then select **Review changes to published work**. Choose a linked task and propose updated work, acceptance conditions, status or a deadline. Select supporting project decisions and explain the change.

Review the previous and proposed values, dependent work and reserved hours. Record the client or approval reference and its evidence. This records the admin's account of client acceptance. It does not authenticate a client signing in.

Internal approval rechecks the current project state under the workspace lock. The task change, release of that task's reservations and decision history are committed together. A work-description change marks its existing estimate stale. Use **Project & team** to review the estimate, then **Team allocation** to reserve a feasible schedule.

A proposal with reserved dependent work is blocked from application until the lead reviews those allocations and creates a fresh proposal. Automatic coordination of multiple task changes comes later in the sequence. The original published plan and its earlier history are retained alongside the change record.

Cancelled proposals remain in history. Retries of an applied change return its saved result. This increment supports existing published tasks. New tasks, task removal, AI matching from follow-up meetings, milestone impact and cross-project schedule recalculation are still planned.

Migration `0007_changes` creates the change history. The matching web and worker require that schema.

## Delivery sequence

1. Persist task-change proposals, before/after review, dependency impact, separate scope acceptance and internal approval, and immutable application history.
2. Propose additions and changes from follow-up meetings using existing project and decision context. Evaluate matching quality with real client requests before automatic use.
3. Expand impact analysis to milestones, blockers, cross-project staffing alternatives and multi-task revisions.
4. Add progress collection, stale-update monitoring and actionable status reports.

The first increment starts Phase 6. The remaining sequence stays open until implemented and verified. Real-world acceptance gates are tracked in [the validation ledger](REAL_WORLD_VALIDATION.md).
