# Codex prompt for a local implementation

Copy the block into a new Codex session with access to your Home Assistant project. Start with discovery and keep deployment separate.

```text
Help me adapt this repository's quarter-hour planner to my Home Assistant,
Tibber, KOSTAL Smart Energy Meter and ENECTOR. Treat the PLENTICORE battery
control as an independent optional feature.

Phase 1 — Read-only assessment
Read README.md, docs/implementation.md, docs/operation.md and planner.py.
Identify the installed versions, time zone, Tibber home and price units,
charger status, source, effective mode and weekly plan. Check whether the
existing adapter supports verified local TLS and authenticated readback.
Use placeholders in reports. Never print credentials, session material or
personal identifiers. Keep secrets out of chat, clipboard, logs and Git.
Do not write to devices, reload services or change dashboards in this phase.
Summarize compatibility, risks, proposed files and rollback. Wait for my
explicit deployment approval before changing the installation.

Phase 2 — Build and verify offline
Use the existing project conventions. Keep calculations in the backend.
Implement Block, Flexible and Manual with only Power and Lock schedule rows.
Support midnight, late starts, equal start and end, price gaps and DST.
Use synthetic fixtures to check every quarter. Test 23:35, earliest 22:00,
ready by 07:00, duration 03:45. Start the search at 23:45.
Keep draft edits separate from the active plan. Show Preview, Start when
inactive, Recalculate when active, and Stop with restoration. Show source,
actual permission, next start, end, average price and actionable warnings.
Never imply that a permitted slot proves charging. Do not silently override
a manual mode or an external schedule edit.

Phase 3 — Approved deployment only
Verify a fresh Home Assistant backup and save the exact current dashboard,
integration, KSEM schedule and source before writing. Use local authenticated
HTTPS/WSS with certificate verification. Keep existing safety limits.
Require a fresh, unambiguous unplugged reading AND zero watts before every
test write. Stop testing if either signal changes or becomes unavailable.
Do not assume zero watts means unplugged. Use only Power and Lock in tests.
Serialize writes, save pending state, compare device readback and recover
the baseline after testing. If restoration is unsafe, report it immediately.
Leave automatic charging disabled unless I specifically ask to keep it on.
Do not change the inverter, battery schedule, unrelated automations or
other dashboards without separate authorization.

Report the exact changes, backup reference, observed and simulated results,
remaining limits and how to stop or roll back. Never publish site data.
```
