# RentEase verification record

**Build:** Local demo with synthetic data · **Date:** 18 November 2026  
**Runtime:** Python 3.12, SQLite and Node.js 24. Each automated test uses an isolated temporary database.

## Executed checks

| Check | Observed result |
| --- | --- |
| Backend suite | **12 of 12 passed**, including six housing tests and six HTTP/SQLite integration tests. Run `python -m unittest -v`. |
| Capacity | Simultaneous acceptance requests for one remaining place produced one HTTP 200, one HTTP 409 and one committed tenancy. Direct concurrent database writers were checked separately. The suite also exercised half-open dates, grouped peak occupancy and capacity edits. |
| Identity and verification | Local student sign-in, demo role accounts, logout, failed login, cross-origin write protection, staff-only document access, office approval, moderation and hiding listings on suspension passed. |
| Repair lifecycle | At the 48-hour and 7-day boundaries, overdue unscheduled requests escalated once. Concurrent workers and repeated runs preserved a single escalation. Timely scheduled cases stayed scheduled. Review, rejection, rescheduling, withdrawal, work start, closure note and tenant confirmation were exercised. |
| Recovery | Backup and restore preserved a committed tenancy, database integrity and the capacity trigger. Reusing a restore destination or copying over the source was rejected. |
| Local load | 500 distinct SQLite listings, 200 concurrent local HTTP clients per scenario, and every response HTTP 200. Signed-in filtered p95 **0.397 s**, maximum 0.413 s. Full unauthenticated catalogue p95 **1.544 s**, maximum 1.639 s. Clients opened connections before timing. TLS, external network, browser rendering and client-side parsing were outside the measurement. Run `python benchmark_search.py`. |
| Combined execution estimate | AST statement-start tracer observed **793 / 982 (80.8%)** across core, housing, identity, repairs and server modules using the combined unit and integration suite. This is a custom measurement, so the standardized unit-only requirement remains unverified. Run `python measure_coverage.py`. |
| Frontend JavaScript | Node syntax validation passed. A DOM/event harness running against the live local API exercised catalogue, combined filters, coordinate map, student sign-in, application and landlord acceptance, notifications, repair report through tenant confirmation, and Office dashboard filters, with 89 successful HTTP responses. Run `node test_frontend.cjs http://127.0.0.1:8768` against a fresh demo server. A second integration harness exercised account registration through suspension, protected document review, uploaded photo moderation, admin audit, and map embed wiring. |

## Acceptance and remaining work

| Brief reference | Status |
| --- | --- |
| FR-01–FR-10, FR-13, FR-14, FR-16 | Core demo implemented. The local identity service issues synthetic student identities. Map includes a coordinate plot and optional OpenStreetMap street context. The demo accepts one photo per listing or repair. Target deployment remains to be tested. |
| FR-11 | In-app notification capture exercised. Optional SMTP relay delivery requires host configuration and end-to-end delivery verification. |
| FR-12 and FR-15 | Optional favorites and matching alerts, and landlord ratings, deferred. |
| OBJ-1 | Timed usability session with at least five participants pending. |
| NFR-01 | Loopback result above. Repeat on the target host with representative search fixtures and HTTPS. |
| NFR-02 | Pilot uptime, external monitoring and maintenance-window evidence pending. |
| NFR-03 / NFR-04 | Local role and document checks, scrypt hashes and session controls in place. Verify TLS at the target proxy and complete the OWASP release checklist with review and retests. |
| NFR-05 | Synthetic data only. The campus retention implementation and policy approval remain open, including verification records with zero or multiple tenancies and retention of backups. |
| NFR-06 / NFR-07 | Native Chromium could not start in this environment because Unix-domain socket creation was blocked. Desktop and mobile rendering, cross-browser checks and formal accessibility remain unverified. |
| NFR-08 | Combined tracer result above. Scoped standardized backend unit-only coverage remains unverified. |
| NFR-09 | Restore tested locally. Optional daily backup worker implemented. Target-host schedule, storage and retention remain to be verified. |
| NFR-10 | Verified Python start command using a new temporary database. Docker Compose recipe included. Docker runtime unavailable and external deployment pending. |

## Design decisions for sponsor review

- Tenancy dates include the start date and exclude the end date.
- The written escalation requirement governs the implementation. Both `reported` and `landlord_review` may escalate once their deadlines arrive. A repair cannot be scheduled from either state once due. A healthy hourly sweep may record escalation up to one interval later.
- The office dashboard counts a vacancy when an approved room has at least one place available today. Repair month groups by creation time. Overdue includes escalated and already-due unscheduled repairs. Sponsor confirmation of those definitions is pending.
- Escalated cases remain visible to the Office. Intervention after escalation, live landlord onboarding and handover approvals remain open.

Source: Moh'd A. Radaideh, *CSP_09 RentEase Capstone Brief*, pp. 14–23.
