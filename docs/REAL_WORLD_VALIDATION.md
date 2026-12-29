# Release evidence and remaining validation

This ledger distinguishes implemented behavior from evidence that it works with real accounts and real teams. Passing simulated-provider tests verifies our handling of the responses in those tests. It does not establish Google's account eligibility, a team's estimate accuracy, or production reliability.

Tests against real SQLite and PostgreSQL databases provide evidence for transactions, tenant checks, conflicts and retries. Seeded workloads establish how the scheduling rules behave for known inputs. Field evaluation must establish whether a team's recorded inputs and those rules describe its work well enough to support commitments.

## Checks requiring real inputs

| Area | Evidence available | Required real test and pass condition | Why still open |
|---|---|---|---|
| Public Google sign-in and session lifecycle | Sign-in was previously verified live. Cookie, CSRF and workspace access checks are automated. | Exercise multiple authorized accounts, logout, expired sessions and role changes using the deployed domain. Verify the Google consent configuration supports the intended public audience. | Registered tester access was sufficient for the prototype. Public onboarding and ongoing consent eligibility require separate acceptance evidence. |
| Google Meet transcript import | Consent was verified with the registered test account. Simulated API tests cover pagination, delayed availability, deduplication and draft creation. | A permitted meeting has a generated transcript. Import every entry into the correct project, generate a reviewable draft, then poll again and verify no duplicate. Compare the retained text with the actual transcript. | The owner confirmed that no eligible transcript is available. Development could exercise API contracts but could not complete this external check. |
| Meet discovery and account permissions | Bounded discovery and connection-change checks pass with simulated responses. | Discover recent conferences with a real connected account. Test an eligible host, an eligible participant and an account denied access. Confirm project selection before import. | Real account and organization policies were unavailable during development. These outcomes cannot be established by mocked permissions. |
| Revocation, grant expiry and delayed transcripts | Local cancellation and replaced-consent tests pass. | Revoke access in Google, observe the failure state, reconnect and retry. Make a transcript available after an initial empty poll. Verify recovery and deduplication. | Requires changes to a real grant and a real conference. OAuth consent alone does not verify the import lifecycle. |
| Allocation recommendations | Deterministic tests cover skills, calendars, leave, dependencies, reservations and concurrent approvals. Browser checks cover approval and rescheduling with seeded data. | A delivery lead supplies current estimates and calendars for at least two projects and two eligible teammates. Compare recommendations with actual availability. Confirm approved reservations, a competing approval, completion and a reschedule. Review false feasibility and false blockers with the lead. | The first increment shipped as an allocation preview. Approval and alternatives followed in later increments. No real team's workload was supplied. The heuristic has no measured delivery-accuracy claim. |
| Planning quality | A live brief-to-task flow was previously verified. Schema and provenance checks are automated. | Review representative client requests with an engineering lead. Measure missing work, unsupported assumptions, duplication, dependency errors and estimate usefulness. | A successful provider request establishes connectivity. It does not measure engineering quality across projects. |
| Hosting recovery and load | Render startup, database readiness and released assets were checked live. CI uses SQLite and PostgreSQL. | Exercise sleep/wake, a processing interruption, quota exhaustion, multiple simultaneous users and recovery on the actual hosting plan. Define traffic and latency targets before load testing. | Prototype hosting and a small smoke test supplied limited operational evidence. No audience-size or reliability target was supplied. |
| Retention and recovery | Tests protect reviewed sources and preserve deletion markers for unused imports. | Use expendable real data to delete an unused import, verify removal of its draft copies and verify no reimport. Independently restore a database backup in an isolated environment. | Deletion tests establish application behavior. Backup restoration and provider-side copies require separate operational verification. |

## Remaining product work

| Scope | Current state | Reason and next delivery boundary |
|---|---|---|
| Phase 5A field evaluation | Open | Requires a participating team's workload and lead assessment. Record anonymized outcomes and changes required by the results. |
| Phase 5B live import acceptance | Open | Requires an eligible transcript. Keep this gate open until the full import-and-repeat test passes. |
| Calendar event discovery | Future extension | The shipped discovery lists recent Meet conferences using existing permission. Upcoming Calendar events require a separate integration and consent scope. |
| Exported transcript document edits | Future extension | Intake retains Meet transcription sessions by resource ID. Google Docs edit reconciliation was not implemented. |
| Published-plan reconciliation and monitoring | Phase 6 | Earlier publication created tasks and estimates. Follow-up changes need their own review, impact analysis and approval history. |
| Risks and milestones as independently managed records | Further Phase 6 work | Context can contain milestones, but a complete impact graph and independently managed risks were not delivered. |
| Meeting participant agent | Phase 7 | Platform access, capture and operating-cost feasibility remain separate gates. Transcript intake does not establish attendance capability. |

## Why earlier status reports overstated completion

The deployed increments were checked for their implemented scope, while some roadmap wording described broader outcomes. Live import and live-team evaluation were carried forward as notes instead of being represented as open acceptance gates. That made “implemented,” “released,” and “validated with real inputs” too easy to conflate.

Phase 5A initially delivered previews. Approval and persistent reservations were added next, followed by alternatives and explicit rescheduling. Discovery, retry controls and retention were also follow-up work. These were incomplete increments at the earlier release boundaries.

This ledger retains those open gates explicitly. A release can be deployed while these checks remain open. Completion claims must name the tested scope and remaining external evidence.
