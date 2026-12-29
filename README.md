# TaskIQ

### From client goals to a delivery plan.

TaskIQ is being built as an AI project manager for software teams. It connects client requirements, technical planning, team capacity and project execution so a delivery lead can decide what to build, who can deliver it, and what needs clarification.

I am building TaskIQ around a simple problem: clients describe outcomes, while engineering teams need an executable plan. A request such as “let customers track their orders” still needs acceptance conditions, frontend and backend work, dependencies, estimates and someone accountable for approving the scope.

## Why TaskIQ?

Turning a conversation into tickets is only one part of project management. The harder work is identifying what is missing, deciding the engineering approach, understanding workload and keeping commitments realistic as requirements change.

TaskIQ brings that context together. AI proposes the work; the delivery lead reviews assumptions and approves commitments. The project retains the source and the reviewed plan so the team can understand why a task exists.

## How the workflow works

```mermaid
flowchart LR
    A[Client request or connected Meet transcript] --> B[Requirements and clarification questions]
    B --> C[Lead reviews requirements]
    C --> D[Engineering tasks, roles, dependencies and effort ranges]
    D --> E[Lead reviews and publishes plan]
    E --> F[Project board and team capacity]
```

1. **Establish context.** Capture project goals, architecture, constraints, team skills and working calendars.
2. **Understand the request.** Use a saved meeting, a brief, or an available transcript from a connected and mapped Google Meet session.
3. **Resolve uncertainty.** Review requirements, acceptance conditions, assumptions and blocking questions before asking for a technical breakdown.
4. **Plan the implementation.** Review role-based engineering work, acceptance criteria, prerequisite tasks and provisional effort ranges.
5. **Approve the work.** Publish the reviewed plan into project tasks and estimates. Follow each task back to its plan and retain revision history.
6. **Inspect capacity.** Compare declared availability, leave and reservations across projects. Unknown estimates and overload remain visible.

## An example

> “Customers should be able to track their orders.”

TaskIQ can propose the order-tracking requirement and ask which statuses customers should see. After that is clarified, the engineering plan can include an authorized order-status API, a tracking interface and appropriate testing, with the required roles and dependencies.

The client does not have to name a developer or specify each implementation ticket. The lead reviews what the AI inferred. Developer assignment and delivery dates are separate decisions; TaskIQ does not yet allocate people automatically.

## What is built

| Capability | Value |
|---|---|
| Google sign-in, private workspaces and roles | Give teams controlled access to project work |
| Project profiles and requirement context | Keep goals, architecture, acceptance conditions and open questions together |
| Team skills, calendars and leave | Make declared availability visible |
| Cross-project capacity and effort ranges | Expose reservations, overload and unknown workload |
| Meeting sources and exact supporting passages | Retain the context behind discussed work |
| Staged AI delivery planning | Review requirements before generating engineering work |
| Review gates and revision history | Preserve accountable decisions and earlier versions |
| Atomic plan publication | Create reviewed tasks and dependency estimates together |
| Native Google Meet transcript intake | Feed mapped meetings into planning when configured and transcripts are available |
| Task list, Kanban and plan/source links | Connect day-to-day execution with its original context |

## What I engineered

- **Structured AI stages:** typed requirements analysis and technical breakdown, separated by human review.
- **Explicit provenance:** distinguish a client's stated requirement from derived engineering work; validate quoted evidence against the source.
- **Deterministic checks:** validate references, dependency cycles, effort bounds, requirement coverage and stale context before publication.
- **Reliable execution:** persist queued work, recover expired processing leases, reject stale results and protect publication against duplicate retries.
- **Controlled integration:** separate Meet consent from sign-in, encrypt offline grants, map sources explicitly to projects and discard disconnected imports.
- **Capacity accounting:** separate remaining effort from calendar reservations so workload is not counted twice or inferred from task counts.

The application uses **Python, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Google OAuth and vanilla JavaScript**. Optional AI features use the **Gemini API**; meeting intake uses the **Google Meet REST API**.

## Release scope

Phases 1–4 are merged and deployed as a prototype. Phase 4 adds staged delivery planning and a native Google Meet connection. The prototype passed a live brief-to-task planning test and Google Meet consent with a registered test account. A real transcript import still needs an eligible meeting. Meet intake requires an available transcript and explicit account consent. The free prototype runs its job processor alongside the web app: processing pauses when the hosting instance sleeps and resumes when TaskIQ wakes. TaskIQ does not attend or record meetings.

A separate Phase 5A increment adds read-only capacity-based owner/date previews; it does not change assignments. Approved capacity-based assignment, updates to existing commitments from follow-up meetings, schedule-impact analysis and a joining meeting agent remain planned capabilities. See the [product roadmap](docs/PRODUCT_ROADMAP.md).
