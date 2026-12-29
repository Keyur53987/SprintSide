# Connected Google Meet intake

SprintSide retrieves platform-generated transcripts from an explicitly connected Google account. Mapping a Meet link associates its recurring meeting sessions with a project. The durable worker then imports available transcripts and prepares requirement drafts.

## Finding and mapping meetings

Use **Find recent Google Meet meetings** in the delivery planner to inspect a bounded list of accessible conferences. Select one to fill the mapping form and confirm its destination project. The existing connection scope supports discovery. No additional Calendar access is requested.

The list shows up to five conferences. A Meet link can also be entered directly. A conference can be discoverable before a transcript becomes available.

## Recovery

Mappings show the last attempt, failure count and sanitized error. The worker retries failures with increasing delays and pauses after six consecutive failures. The owner or workspace admin can retry after checking account permissions. Manual retries are limited to one per minute per mapping.

Stopping a mapping or disconnecting an account invalidates pending imports. Reconnecting requires a fresh OAuth flow. Recent discovery also discards its response if the connection changes during its Google request.

## Retention

Admins can delete unused imported sources and their unpublished plans. A content-free import marker prevents automatic restoration on the next poll. Sources supporting task proposals, published plans or requirement records require review of those references before deletion.

Google Meet transcript entries are available through the API for 30 days after a conference ends. Polling uses a rolling window within that limit. Each transcription session has a distinct resource identifier, which is retained for attribution and deduplication. Edits to an exported Google document are outside this Meet API intake.

Sources

- [Google Meet artifacts and retention](https://developers.google.com/workspace/meet/api/guides/artifacts)
- [Transcript session identifiers](https://developers.google.com/workspace/meet/api/reference/rest/v2/conferenceRecords.transcripts)
- [Meeting space access](https://developers.google.com/workspace/meet/api/reference/rest/v2/spaces/get)

## Verification

Automated checks cover complete paginated imports, deduplication, bounded retries, permission failures, consent replacement, cancellation during fetch, deletion markers and account changes during discovery. The owner has no eligible transcript available for a live import test, so that release gate remains open.

Migration `0006_meet_controls` adds retry accounting and permits deleted imports to retain their deduplication marker. The matching web and worker processes require this migration.
