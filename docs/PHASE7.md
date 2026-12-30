# Phase 7 meeting-agent feasibility

Status: the Media API route remains blocked. The owner has chosen a self-hosted browser participant. The review branch implements the browser worker, project scheduling, stop controls, local transcription and automatic source/draft handoff. It is not deployed or live-validated. See [the integrated agent runtime](MEETING_AGENT.md). Official sources for the original API review were checked on December 29, 2026.

## Intended outcome

A clearly identified SprintSide participant attends a client meeting, captures authorized content and feeds the project's requirements and revision workflow. Attendance requires a real test of host admission, participant notice, media access, capture reliability and operating cost.

## Platform findings

| Candidate | Verified behavior | Effect on this project |
|---|---|---|
| Google Meet Media API | The preview is discontinued, new signups are closed, and existing access ends January 15, 2027. | This API cannot support a durable new implementation. |
| Google Meet REST API | Remains supported. Google recommends it for meeting workflows after the Media API shutdown. | Continue the implemented transcript intake. Agent attendance and live capture remain unverified. |
| Google Meet add-ons | Provide an embedded collaboration interface. | This requires a separately chosen product workflow. The documentation does not establish a replacement for unattended attendance. |
| Zoom Meeting SDK | Current documentation directs AI notetakers to RTMS. | Earlier SDK bot examples do not establish a currently supported path. |
| Zoom RTMS | Supplies live audio, video and transcript data to an application and requires account credits. | Needs an explicit platform and cost decision. The media-stream experience differs from the requested participant. |

These findings concern supported integrations. They do not establish that every browser-based technique is impossible. A browser-capture prototype would require separate evaluation of platform permissions, participant notice, reliability and maintenance.

## Current decision

Keep Google Meet as the primary platform and preserve the existing native transcript connector. The owner has authorized a self-hosted browser-participant prototype without a third-party meeting-bot vendor. Zoom follows later and is outside this experiment. The new prototype uses regular guest admission, explicit recording attestation, a chat notice, isolated PulseAudio capture and optional local transcription. See [prototype run instructions](../experiments/meet_agent/README.md). Real attendance, audio reliability, platform compatibility and operating cost remain feasibility gates; implemented code alone does not establish them. The deployed web app still does not attend meetings.

This implementation branch incorporates the Phase 6 foundation to maintain a single migration chain. It does not release either phase.

## Gates before attendance implementation

1. Identify an available integration path and verify access with the actual project credentials.
2. Confirm the intended experience, including whether a participant must appear in the meeting.
3. Establish host permission, participant notice, capture controls and a real meeting permitted for testing.
4. Test admission, media acquisition, interruption, stopping and cleanup in that meeting.
5. Measure resource use, provider cost and concurrency on the intended hosting plan.
6. Verify that retained content reaches the correct project once, with attribution and review before changing commitments.

Scheduling, join lifecycle, processing and operational monitoring follow those gates. Documentation review can verify a platform restriction. Simulated joins and fake audio cannot establish real attendance.

## Official sources

- [Google Meet product documentation](https://developers.google.com/workspace/meet)
- [Meet release notes, October 28, 2026](https://developers.google.com/workspace/meet/release-notes)
- [Zoom Meeting SDK usage policy](https://developers.zoom.us/docs/meeting-sdk/)
- [Zoom Realtime Media Streams](https://developers.zoom.us/docs/rtms/)
