# RentEase project management plan

**SE440 Software Project Management · CSP_09 · Draft for team review**

**Team, members and section authors** — To be supplied from the actual roster. The lead role shown in each section is a proposed assignment. **Sponsor** — Manager of the Student Housing Office, played by the teaching assistant (TA). **Baseline status** — Proposed. All time, cost, staffing and benefit values in this report are planning assumptions in the course scenario.

## 0. Project charter and business case

*Proposed lead — Project manager and business analyst.*

RentEase replaces a notice board, e-mail threads and phone calls with a workflow for verified student rooms, tenancy decisions and repair accountability. Deliver a working MVP by Week 14 that the Office can use to plan a pilot with 20 landlords. The sponsor authorizes the scope, resolves policy choices and records final acceptance. The project manager tracks delivery, resources and changes. University IT owns hosting and operational technical acceptance. The data protection officer reviews personal-data handling.

| Objective | Acceptance measure |
| --- | --- |
| OBJ-1 Find and apply | At least five participants perform a realistic find-and-apply task. Record completion, elapsed time and blockers. Success requires submission in under two minutes for every participant. |
| OBJ-2 Prevent over-letting | For every room and date, accepted tenancies stay at or below capacity. Database tests demonstrate the invariant with competing requests. |
| OBJ-3 Escalate overdue repairs | End-to-end tests show automatic Office escalation for unscheduled cases at 48 hours urgent and seven days routine. |
| OBJ-4 Provide visibility | The Office can reconcile vacancies, average rent by area and open, overdue and closed repair counts by landlord and month. |
| OBJ-5 Accept a secure MVP | Required acceptance scenarios pass and the release checklist has zero open high or critical OWASP findings before the Week 14 demonstration. |
| OBJ-6 Control effort and schedule | Finish within the planning budget and within one week of the approved schedule, while respecting the course deadline. |

**Illustrative economic case.** Base development effort is 616 hours at a notional 4 JOD/hour, or JOD 2,464. Model annual benefits at JOD 1,300. Routine listing administration saves five hours a week for 40 weeks at JOD 5/hour, and reduced scam investigations and repair chases save 50 additional hours per year at JOD 6/hour. The model assumes those hours are distinct. Track scam reports per 100 published listings and overdue repair counts against an Office baseline to see if the assumed benefits materialize. Value basic hosting, backup and support at JOD 180/year. At 6% over three years, with flows at year-end, NPV is about **JOD +530** before reserve use. At 70% of expected gross benefits, it is about **JOD −513**. The cash budget assumes eligible free or campus tooling.

## 1. Introduction and project overview

*Proposed lead — Project manager.*

This plan covers initiation and planning (Weeks 1–7), then execution, monitoring and closure (Weeks 8–14). Deliverables comprise the PMP, MVP and source repository, technical and acceptance evidence, deployment package and operational handover. Use the [repository README](../README.md) for running the product and the [verification record](VERIFICATION.md) for actual checks and limitations. The scenario and all proposed fixtures are invented.

| Term | Meaning |
| --- | --- |
| Office / TA | Student Housing Office / teaching assistant playing its manager |
| MVP / PMP | Minimum viable product / Project Management Plan |
| OIDC / SSO | OpenID Connect / single sign-on |
| PV / EV / AC | Planned value / earned value / actual cost, measured here in effort hours |
| M / S / C | Must / Should / Could in the brief’s MoSCoW prioritization |

**Baseline source.** Moh'd A. Radaideh, *CSP_09 RentEase Capstone Brief*, first edition, October 2026, pp. 6–23 (supplied with the assignment). The proposal follows Table F.2 and CSP09.1–8. Maintain versioned updates and record feedback, accepted changes and evidence at each checkpoint.

## 2. Development approach and life cycle

*Proposed lead — Project manager and architect.*

Use a hybrid life cycle. Baseline requirements, milestones, quality gates and business risks in Part 1. In Part 2, run three two-week sprints using a prioritized backlog, sprint planning, short stand-ups, demo, retrospective and written status. Demo one complete role-to-role workflow each sprint. Spike identity, capacity and the repair state machine early. Hold the Week 7 baseline until change control accepts a revision. Rotate status presenters so every member presents at least once.

## 3. Project organization and governance

*Proposed lead — Project manager.*

A six-person illustrative team allocates one PM/business analyst, one architect, two developers, one quality lead and one DevOps lead. R = responsible, A = accountable, C = consulted, I = informed. A named allocation is required for submission.

| Decision or deliverable | A | R | C / I |
| --- | --- | --- | --- |
| Scope and acceptance baseline | Sponsor / TA | PM, analyst | Office users, students, landlords, team |
| Design and code | Architect | Developers | Quality lead, DevOps |
| Test and release evidence | Quality lead | Developers, DevOps | Architect, PM |
| Pilot cutover and rollback | University IT | DevOps | Office, data protection officer, quality lead |
| Verification, disputes and suspensions | Office manager | Office staff | Student union, data protection officer, landlord as appropriate |
| Final course acceptance | Sponsor / TA | PM | Team, Office, IT |

The change control board comprises the sponsor, PM, analyst, architect and quality lead, with IT or privacy input where affected. The sponsor decides baseline scope, and the technical lead decides implementation within it. Keep decisions and review comments in the shared repository. Pair or cross-review consequential changes. Raise blockers by the next working day. Schedule a proposed 30-minute sponsor meeting every two weeks.

## 4. Scope and requirements management plan

*Proposed lead — Business analyst.*

**MVP scope.** Student and staff sign-in, external landlord registration and document review, properties/rooms/photos, listing moderation, search and map, applications and tenancies, repair reporting and scheduling with confirmation, automatic escalation, notifications, dashboards, suspension, audit and test-server deployment. FR-12 and FR-15 are deferred beyond the MVP. Exclusions include payments and deposits, legal contracts and signatures, credit checks, roommate matching, native apps and use beyond the university.

**Work breakdown.** W1 inception and stakeholder review. W2 requirements, design and project controls. W3 identity, verification and listing supply. W4 discovery, application and availability. W5 repairs, communications and oversight. W6 release readiness, pilot preparation and handover. W7 closure and presentation preparation.

The following baselines define acceptance intent. Test IDs are report references, with execution status and commands recorded in [verification](VERIFICATION.md). Design labels refer to the components and paths in Section 5.

| ID | Priority | Acceptance criterion | Design and verification |
| --- | --- | --- | --- |
| FR-01 | M | Student signs in via a simulated OIDC flow. Landlord registers with e-mail/password. Office and Admin authenticate with distinct roles and permissions. | Identity and session gate · F01 role matrix, login and negative authorization |
| FR-02 | M | Office can review identity and ownership documents, record verification and permit only verified landlords to publish. | Verification and private uploads · F02 verify/reject and direct-access denial |
| FR-03 | M | Owner creates property and room with address, rent, bills included, capacity, facilities, photos and availability. Invalid fields and cross-owner writes are rejected. | Inventory and uploads · F03 create/read validation |
| FR-04 | S | New listing stays out of search until Office approval. Office may reject it with a reason. | Moderation and search · F04 pending/approved/rejected visibility |
| FR-05 | M | Search combines area, rent, room type, facilities and availability date. The map shows the same eligible listings. | Search, coordinates and map · F05 filter combinations and list/map parity |
| FR-06 | M | Student sends application message. Owner accepts or declines once and the student sees the outcome. | Application controller · F06 end-to-end roles and decisions |
| FR-07 | M | Acceptance creates exactly one tenancy. Over-capacity overlapping requests are rejected atomically, including competing writes. | Tenancy transaction and database capacity guard · F07 database and concurrent integration |
| FR-08 | M | A tenant with an applicable tenancy can submit category, urgency, description and photos. An unrelated student cannot submit or read the case. | Repairs, tenancy gate and private photos · F08 happy path and ownership |
| FR-09 | M | Landlord schedules and starts a repair, saves a completion note, and the tenant confirms the fix. Only a scheduled repair can start. | Repair transition rules · F09 state/role/required fields |
| FR-10 | M | A still-unscheduled urgent/routine case reaches Office after 48 hours/seven days respectively. Repeated job runs preserve a single escalation trail. | UTC deadlines and scheduled job · F10 controllable clock, thresholds and idempotency |
| FR-11 | S | Application decisions, new repairs, schedule changes and escalations generate one appropriately addressed notification per event. Pilot requires delivery evidence from the configured relay. | Notification adapter · F11 message capture, recipients, event types and pilot SMTP delivery |
| FR-12 | C | Deferred. A future student can save a listing and opt in to alerts for matching new listings. | Future favorites and matching · F12 deferred |
| FR-13 | M | Office can identify vacant rooms, average rent by area and repair counts for open, overdue and closed, filterable by landlord and month. | Office analytics · F13 reconcile against a seeded fixture |
| FR-14 | S | Office records a suspension reason. All affected listings disappear from public queries and the landlord cannot republish while suspended. | Moderation and search authorization · F14 direct/list/map visibility and republish |
| FR-15 | C | Deferred. A future eligible tenant can rate the landlord once after tenancy ends. | Future tenancy rating · F15 deferred |
| FR-16 | S | Admin can view actor, action, target and timestamp for verifications, moderation decisions and escalations. Access is role-limited. | Audit log · F16 event completeness and access |

| ID | Acceptance criterion | Design and verification |
| --- | --- | --- |
| NFR-01 | At least 95% of searches complete in under 2 s with 200 concurrent users and 500 listings. Record time distribution and errors. | Indexed queries · N01 repeatable seeded load test |
| NFR-02 | At least 99% pilot availability. Schedule maintenance outside 08:00–22:00 campus local time. | Health monitoring and maintenance calendar · N02 pilot uptime report |
| NFR-03 | HTTPS for all pilot traffic, salted landlord password hashes, student SSO, deny-by-default role and ownership rules, Office-only verification documents. | TLS edge, identity and private storage · N03 transport, roles, hashes and document-access checks |
| NFR-04 | No open high or critical findings on the release OWASP Top 10 checklist. | Threat model and hardening · N04 signed checklist and retest evidence |
| NFR-05 | Minimize personal data to the approved categories and apply a 12-month retention period after tenancy ends under university policy. | Retention rules and lifecycle job · N05 boundary, active tenancy, backups and Office/privacy review |
| NFR-06 | User journeys meet WCAG 2.1 AA. | Semantic responsive UI · N06 manual and automated accessibility protocol |
| NFR-07 | Current Chrome, Firefox, Safari and Edge and mobile widths from 360 px pass priority flows. | Responsive cross-browser UI · N07 recorded browser/device matrix |
| NFR-08 | Back-end automated unit tests achieve at least 70% statement coverage. | Test suite · N08 recorded scoped coverage report |
| NFR-09 | Daily backups and at least one successful restore before go-live. | Database/upload recovery plan · N09 scheduler checks and timed restore rehearsal |
| NFR-10 | Deploy from the repository with one command or pipeline run. | Container and configuration · N10 clean-host deployment and health check |

**Capacity boundary.** Use half-open intervals `[start, end)`, so a tenancy ending on the day another begins releases its space. For a room with capacity two, two intersecting tenancies can coexist. Reject a third tenancy that creates a three-way occupancy at any point, while permitting partial intersections where peak occupancy remains two. Require a test that demonstrates the losing competing write leaves the application and tenancy consistent.

**Escalation boundary.** A still-eligible repair is overdue at its UTC deadline. Test 47 h 59 m, 48 h and just after for urgent, and the equivalent boundaries around seven days for routine. A timely scheduled repair leaves the escalation queue. The hourly worker introduces up to one polling interval of latency after the eligibility deadline.

**Change control.** Log a unique ID, requester, rationale and trace IDs. Assess scope, effort, deadline, security and operational effects. The board records approve/defer/reject with rationale. Apply accepted changes to the baseline, affected tests and configuration. The PM logs and communicates the revised version.

## 5. Architecture and design description

*Proposed lead — Software architect.*

**C4 context view**

```mermaid
flowchart TB
    Student["Students and tenants"] --> System["RentEase"]
    Landlord["Private landlords"] --> System
    Office["Housing Office and administrators"] --> System
    System --> IdP["Student identity test boundary"]
    System --> Mail["Mail capture or relay"]
```

**C4 container view.** The responsive browser UI uses the same-origin API. The Python application owns business rules, including the demo identity flow and repair scheduler. The map plots stored coordinates and provides a matching list. OpenStreetMap provides online street context. The local plot and list remain available separately.

```mermaid
flowchart TB
    Users["Student, landlord, Office and admin users"] --> Browser["Browser UI"]
    subgraph Product["RentEase"]
        Browser --> API["Python API and scheduler"]
        API --> Data[("SQLite")]
    end
    API --> Mail["Optional SMTP relay"]
```

**Deployment view.** The pilot target is one managed host with a TLS edge, one application container and a private persistent database volume. This diagram describes the target infrastructure.

```mermaid
flowchart TB
    Browser["Browser and responsive UI"] --> Edge["HTTPS reverse proxy"]
    subgraph Host["Pilot host"]
        Edge --> App["Python application and scheduler"]
        App --> Data[("SQLite data and private uploads")]
    end
    App --> Mail["E-mail adapter"]
    App --> IdP["Approved student identity provider"]
    Data --> Backup["Restricted backup destination"]
```

**Data model**

```mermaid
erDiagram
    USER ||--o{ APPLICATION : submits
    USER ||--o{ TENANCY : occupies
    USER ||--o{ PROPERTY : owns
    PROPERTY ||--o{ ROOM : contains
    ROOM ||--o{ LISTING : advertised_by
    LISTING ||--o{ APPLICATION : receives
    APPLICATION ||--o| TENANCY : creates
    ROOM ||--o{ TENANCY : houses
    TENANCY ||--o{ REPAIR_REQUEST : authorizes
    USER ||--o{ AUDIT_ENTRY : acts
```

Landlord verification is tied to the landlord identity. Verification documents and listing and repair photos live in database BLOB fields and are served through the application. The repair record includes visit scheduling and closure fields. Scheduled system actions have no user actor in the audit trail. Coordinates are stored at property level. Normalize repair deadlines to UTC and record starts, ends, and event times consistently.

**Eight-state repair model.** The overdue branch starts from the unscheduled states, aligning with FR-10 and the text below Figure CSP09.2. Landlord completion is recorded before the tenant confirms, within the In repair state. Confirm withdrawal and Office handling policy at the stakeholder review.

```mermaid
stateDiagram-v2
    [*] --> Reported
    state "Landlord review" as Review
    state "In repair" as InRepair
    Reported --> Review: Needs assessment
    Review --> Rejected: Landlord rejects
    Reported --> Scheduled: Visit set
    Review --> Scheduled: Visit agreed
    Scheduled --> InRepair: Work starts
    InRepair --> Resolved: Tenant confirms after completion note
    Scheduled --> Withdrawn: Tenant withdraws
    Reported --> Escalated: Deadline reached
    Review --> Escalated: Deadline reached
```

**Key sequences**

```mermaid
sequenceDiagram
    actor Student
    participant API
    participant DB
    Student->>API: Submit listing and message
    API->>DB: Check eligibility and create application
    DB-->>API: Save pending decision
    API-->>Student: Show submitted application
```

```mermaid
sequenceDiagram
    actor Landlord
    participant API
    participant DB
    participant Mail
    Landlord->>API: Accept application with tenancy dates
    API->>DB: Begin write and verify pending ownership
    API->>DB: Insert tenancy under capacity guard
    alt Capacity available
        API->>DB: Mark accepted and commit
        API->>Mail: Queue or capture decision
        API-->>Landlord: Show tenancy
    else Capacity exhausted
        API->>DB: Roll back
        API-->>Landlord: Show conflict
    end
```

```mermaid
sequenceDiagram
    participant Job
    participant DB
    participant Mail
    participant API
    actor Office
    Job->>DB: Claim overdue unscheduled repairs
    Job->>DB: Persist escalation and audit event
    Job->>Mail: Queue or capture escalation
    Office->>API: View escalated cases
    API->>DB: Query authorized repair data
    API-->>Office: Show cases
```

**REST outline.** The application uses GET for reads and POST for state changes. Protected routes apply server-side role and ownership rules. See the [HTTP router](../server.py), [identity flow](../identity.py), [inventory and tenancy rules](../housing.py) and [repair workflow](../repairs.py).

| Resource | Representative routes |
| --- | --- |
| Health and identity | GET `/health`, `/api/me`, `/oidc/start`, `/oidc/callback`. POST `/api/register`, `/api/login`, `/api/logout`. |
| Supply and discovery | GET/POST `/api/listings` and `/api/properties`. POST `/api/listings/{id}/moderate`. |
| Application and tenancy | GET/POST `/api/applications`. POST `/api/applications/{id}/decision`. GET `/api/tenancies`. |
| Repairs | GET/POST `/api/repairs`. POST `/api/repairs/{id}/action`. GET `/api/repairs/{id}/photo`. |
| Office and audit | GET `/api/verifications` and associated protected files, `/api/dashboard`, `/api/audit`. POST verification decisions and landlord suspension. |

**Screen wireframes.** Each row lists the top-to-bottom screen order and primary controls. See the [browser entry point](../static/index.html) for the implementation.

| Screen | Layout in reading order |
| --- | --- |
| 1. Sign-in | Product header · student test sign-in · landlord sign-in/register · Office/Admin access · sign-in feedback |
| 2. Find a room | Area/rent/room/facilities/date filters · result count · listing cards and accessible map/list controls · listing detail and apply |
| 3. Application and tenancy | Listing and dates · short message and submit · decision history and tenancy summary · landlord decision controls for owned rooms |
| 4. Repair workspace | Tenancy selection · category/urgency/description/photos · case state and deadline · role-specific schedule, completion and confirmation controls |
| 5. Office workspace | KPI summary · vacancy/rent/repairs by landlord and month · verification and listing moderation queues · escalations and suspension reason |

| Decision | Rationale and trade-off |
| --- | --- |
| ADR-01 · Python standard library and same-origin vanilla UI | Reduces dependencies and supports a small vertical slice. A hosted pilot requires an approved TLS edge and operational server review. |
| ADR-02 · SQLite, serialized writes and a database guard | Protect peak capacity in the acceptance transaction and database constraints/triggers. A second writer must wait or receive a bounded conflict. Reassess database choice on measured write contention. [SQLite transaction documentation](https://www.sqlite.org/lang_transaction.html) |
| ADR-03 · UTC and periodic scheduler | A clock-controlled job is predictable and cheap to host. Persist deadlines and use conditional transitions to make processing safe on retry. |
| ADR-04 · Simulated student identity, separate landlord credentials | Preserves the two identity sources for the capstone. Turn off demonstration identities for real participant environments and qualify the configured identity provider. [OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html) |
| ADR-05 · Coordinates and e-mail adapters | The MVP plots stored coordinates locally on a relative grid and keeps the matching list available. The online OpenStreetMap view provides street context, with the local plot available when networking is restricted. Local capture makes automated notification evidence repeatable. Pilot requires provider and relay checks. |

## 6. Schedule management plan

*Proposed lead — Project manager.*

| Weeks | Milestone or planned sprint outcome | Base effort |
| --- | --- | ---: |
| 1–7 | Week 2 charter and roles, Week 4 requirements review, Week 7 PMP 0–16 checkpoint and outlines for 17–20. Include early design spikes, test fixtures and release planning. | 328 h |
| 8–9 | Sprint 1 — identity, verification, inventory and moderated listings. Review capacity and repair designs. | 92 h |
| 10–11 | Sprint 2 — search/map, applications, tenancy capacity and notification events. | 92 h |
| 12–13 | Sprint 3 — repairs, escalation, dashboards, release rehearsal and deployment path. | 92 h |
| 14 | Final PMP 0–20, demonstration evidence and closure | 12 h |
| 15 | Presentation/discussion and individual course test | Course assessment |

Critical path is scope baseline → identity and inventory → application and database acceptance → tenancy-linked repair and escalation → acceptance/release rehearsal → final report. Treat optional enhancements and visual polish as parallel work. Track forecast dates at sprint reviews, replan if a milestone forecasts more than one week late and escalate any threat to Week 14 immediately.

## 7. Cost management plan

*Proposed lead — Project manager.*

| Work | Estimate per requirement in hours | Total |
| --- | --- | ---: |
| Identity and supply | FR-01 26, FR-02 26, FR-03 24, FR-04 14, FR-14 12, FR-16 12 | 114 |
| Search, tenancy and communication | FR-05 30, FR-06 20, FR-07 28, FR-11 18 | 96 |
| Repairs and oversight | FR-08 26, FR-09 28, FR-10 24, FR-13 30 | 108 |
| Deferred options | FR-12 21, FR-15 14 | 35 |
| Cross-cutting | Planning, NFR evidence, integration, release and handover | 298 |

Base estimate is 318 FR hours plus 298 cross-cutting hours, or 616 hours. Add 16 contingency hours for known risks (BAC 632 h, JOD 2,528 at the notional rate) and 40 management reserve hours under sponsor control (total 672 h). This fits six members × eight hours × 14 weeks. Use campus hosting or a verified free tier. Record actual eligibility, compute and disk limits, backups and map/geocoding quotas before pilot. If constrained, use a campus VM and a list view or locally stored coordinates. Confirm any cash expense with the sponsor.

Track PV, EV and AC at each sprint close. Credit EV only at the defined completion gate. Compute schedule variance `EV − PV`, cost variance `EV − AC`, SPI `EV/PV` and CPI `EV/AC`. Baseline cumulative PV before planned contingency use is 420 h, 512 h and 604 h at the sprint closes. Illustrative Sprint 1 with EV 407 h and AC 428 h yields SV −13 h, CV −21 h, SPI 0.97 and CPI 0.95. Investigate either index under 0.90 and submit a recovery plan if needed.

## 8. Resource management plan

*Proposed lead — Project manager.*

| Role | Primary skills | Backup / pairing |
| --- | --- | --- |
| PM/analyst | Facilitation, requirements, effort tracking | Quality lead |
| Architect | Data modeling, state machines, security design | Back-end developer |
| Developer 1 | Python, SQLite, tests | Architect |
| Developer 2 | UI, accessibility, browser checks | Quality lead |
| Quality lead | Test design, fixtures, traceability | Both developers |
| DevOps lead | Containers, CI, backup and recovery | Architect |

Allocate eight hours per person per week on average. Onboard through a local run with synthetic role accounts, repository conventions and a worked demonstration of one business rule. Plan pairing on identity, capacity, repair tests and restore rehearsal so two people can explain each. Actual allocations and contributions belong in the shared repository history and status reports.

## 9. Stakeholder engagement and communications plan

*Proposed lead — Business analyst.*

| Stakeholder | Power / interest | Engagement and evidence |
| --- | --- | --- |
| Sponsor / Office manager | High / high | Fortnightly review and each sprint demo. Decisions on scope, complaints and acceptance in decision log. |
| Office staff | High / high | Review verification, moderation queues, escalation and dashboards. Record walkthrough feedback and workflow decisions. |
| Student applicants and tenants | Medium / high | Prototype walkthrough, timed usability test with at least five participants and repair language review. Record anonymized findings. |
| Private landlords | Medium / high | Onboarding and listing/repair walkthrough. Record friction and suggested changes. |
| Repair contractors | Low / medium | Ask landlord and sample contractor to review visit details and access instructions. |
| University IT | High / high | Review hosting, SSO, backup and cutover at checkpoints. Record handover acceptance and ownership. |
| Data protection officer | High / high | Review data map, retention, document access, suspension disclosures and deletion expectations before any real data use. |
| Student union housing officer | Medium / high | Review escalation, withdrawal, suspension and appeals scenarios before baseline and again before pilot. |

Balance quick landlord enrollment with document review by using a short checklist, review status and correction feedback. Protect student search by publishing only approved inventory and immediately hiding suspended listings. Give Office staff an audit trail, reasons and a manual dispute channel. Capture each issue, policy owner, decision and follow-up in the stakeholder log. Share a concise weekly team status, fortnightly sponsor summary and immediate escalation for privacy, capacity or deadline incidents. Consultation entries await actual evidence.

## 10. Risk management plan

*Proposed lead — Project manager and quality lead.*

Score probability and impact 1 low, 2 medium, 3 high. Multiply for exposure and review scores weekly or when a trigger occurs. Scores of 6–9 require a named response and a sprint review checkpoint.

| ID | Risk and trigger | P×I | Owner | Response |
| --- | --- | ---: | --- | --- |
| R-1 | Concurrent acceptance exceeds capacity in a race test | 2×3 | Architect | Enforce the rule in the write transaction and database. Reserve 4 h for regression work. |
| R-2 | Too few pilot landlords enrolled by Sprint 1 | 2×2 | Analyst | Ask the sponsor to recruit early. Simplify the checklist and schedule staggered cohorts. |
| R-3 | Verification file or contact data reachable by an unauthorized role | 2×3 | Quality lead | Keep files outside public routes and verify all access paths. Reserve 4 h for fixes. |
| R-4 | Deadline behavior changes around weekends, zones or downtime | 2×3 | Developer 1 | Use UTC, deterministic time and restart/idempotency tests. Reserve 3 h. |
| R-5 | Map/geocoding service returns quota errors | 2×2 | Developer 2 | Cache property coordinates and keep list search navigable. |
| R-6 | OIDC integration remains blocked at Sprint 1 close | 2×3 | Architect | Spike by Week 7, use a gated local simulation and qualify target configuration. Reserve 5 h. |
| R-7 | Free host lacks reliable persistent storage or TLS | 2×3 | DevOps lead | Verify prerequisites and fall back to an approved campus VM. |

Monitor residual scores, response owners and due dates. The planned contingency totals 16 hours. Review material or recurring risks with the sponsor.

## 11. Quality management plan

*Proposed lead — Quality lead.*

Track acceptance coverage of Must requirements, capacity and escalation regression results, open defects by severity, backend statement coverage and pilot security/accessibility evidence. Definition of Done requires acceptance checks and negative cases, peer review, passing relevant automated checks, trace link and updated user/operational instructions where affected. Use architecture review for the capacity guard and repair lifecycle, and release review for protection of uploaded documents. Block pilot release on failed Must requirements, high/critical security findings, failed restore or unresolved owner handover.

## 12. Security and privacy plan

*Proposed lead — Architect and quality lead.*

| Threat | Proposed control and verification |
| --- | --- |
| Cross-role or cross-owner access | Apply server-side role and ownership checks to entity and file operations. Make verification documents Office-only, including direct URL attempts. |
| Session misuse or credential exposure | Require TLS at the pilot edge. Store salted password hashes, use secure cookie settings in the hosted environment and validate state/nonce for configured OIDC. Keep secrets out of logs and the repository. |
| Malicious or oversized uploads | Limit type and size and verify content. Generate opaque storage names, keep protected paths outside the public file root and redact references in logs. Verify authorization and rejection paths. |
| Injection and browser content execution | Use parameterized SQL, controlled rendering and expected data types. Verify output encoding and controls on state-changing requests. |
| Excess collection or retention | Collect only approved data. Determine eligibility 12 months after the relevant tenancy ends. Run a scheduled, auditable purge with deletion review and test cases for active or shared records. |
| Audit, backup or notification leaks | Limit access, record minimal metadata, keep private backups and use notification links/identifiers with sensitive contents confined to the application. |

Approve retention for verification records with no linked tenancy, rejected evidence, accounts with multiple tenancies, and restore handling with the data protection officer. Confirm backups expire on an approved rotation and reapply purge rules after restore. For NFR-04, document checks and disposition for each category in the [OWASP Top 10:2025](https://owasp.org/Top10/2025/). The [verification record](VERIFICATION.md) contains evidence and open checks. University policy approval and any live personal-data handling remain pilot prerequisites.

## 13. Sourcing and tooling plan

*Proposed lead — Architect and DevOps lead.*

Build the application, domain rules, UI and fixtures in-house. Choose Python standard-library HTTP and SQLite for a portable, zero-install demo runtime and clear acceptance transactions. Reuse browser features for the responsive UI and test basic navigation without an external map dependency. Use Docker for reproducible packaging and campus-managed hosting if free-tier persistence or quotas are insufficient. Delegate university identity, live SMTP and approved TLS to established services for pilot use. Keep a dependency and asset inventory, document third-party terms, map attribution and licensing, and check base image provenance. [Docker Compose documentation](https://docs.docker.com/compose/)

## 14. Configuration management plan

*Proposed lead — DevOps lead.*

Version source, schema, fixtures, UI assets, requirements, test scripts, deployment configuration and docs. Baseline repair categories, urgency deadlines (48 and 168 hours), escalation polling and allowed upload types and sizes. Track changes with labeled issues, reviewed branches and release tags. Require an exact commit, schema version, runtime image, environment and evidence reference on each release record. Use environment configuration for identity, TLS/proxy settings, SMTP and secret values with no production or pilot secrets in Git. Keep an example config with dummy values.

## 15. Construction plan

*Proposed lead — Architect and developers.*

Sprint 1 delivers identity/verification/listing workflows and prototypes the repair state machine and capacity guard. Sprint 2 delivers search, map, application and tenancy acceptance with protected writes, plus notification plumbing. Sprint 3 completes repair transitions, escalation job, Office measures, deployment and release checks. Use feature branches and small reviews. Follow consistent interfaces, parameterized database access, explicit transactions, predictable errors and testable clock injection. CI should run automated checks, collect coverage and publish a tagged deployment artifact after approval. Record actual CI and sprint results in the repository.

## 16. Test plan

*Proposed lead — Quality lead.*

Use local fixtures for unit and database tests, a clean isolated app for integration tests, a staging build for browser and restore rehearsals, and a controlled pilot environment for operational validation. Enter system tests when features are traceable and a fresh seed starts reliably. Exit when all Must acceptance cases pass and evidence includes version, environment, result, known defects and rerun information.

| Priority check | Method and required evidence |
| --- | --- |
| F07 capacity | Direct inserts/updates and concurrent application acceptance through separate connections. Include capacity >1, a boundary-touching interval, simultaneous requests and atomic rejection. |
| F09–F10 repair | Cover allowed transitions and invalid actors, both deadline boundaries with a fake clock, exclusion after scheduling, retries and audit/notification outcome. |
| OBJ-1 usability | At least five participants, from a defined signed-in search start to application confirmation. Record timings and task failures and iterate on blockers. |
| N01 search load | Generate 500 listings, ramp to 200 concurrent users and report median/p95, the proportion under 2 s and failures for a defined request mix. |
| N03–N04 protection | Test authenticated roles and object-level denial, upload boundaries and confidential file retrieval. Record OWASP checklist status/finding severity and retest outcomes. |
| N06–N07 UI | Test keyboard access, focus, labels, error recovery, contrast and reflow at 360 px. Log browser versions and core flows on Chrome, Firefox, Safari and Edge. [WCAG 2.1](https://www.w3.org/TR/WCAG21/) |
| N08–N10 readiness | Collect back-end statement coverage, run clean-host installation, test daily backup and restore the database and confirm protected attachments, and verify basic role flows after restore. |

Log defects with reproduction details, severity, owner, target release and retest. Freeze releases with unresolved critical defects. Review actual results and gaps in [verification](VERIFICATION.md).

## 17. Implementation and deployment plan

*Proposed lead — DevOps lead and project manager.*

Use local development with synthetic users, a seeded test system and an IT-managed pilot environment. The [Compose configuration](../compose.yaml) defines a local demo with persistent data and an application health check. Use the [README](../README.md) for the invocation and prerequisites. Record a pilot-specific configuration and use the [maintenance command](../maintenance.py) for rehearsal and recovery planning. Before pilot, verify image, DNS/TLS, HTTPS cookies, identity settings, notifications, roles and health checks. Copy production-like synthetic data into a clean environment. Rehearse backups and restore using the database and its protected attachments.

| Pilot step | Proposed completion evidence |
| --- | --- |
| Recruit 20 landlords in two cohorts of ten | Sponsor-approved invitation and roster, Office contact and training dates |
| Onboard and verify | Office receives required documents through the private workflow, checks identity and ownership, records decisions within two working days, and offers a correction path |
| Moderate supply | Review each first listing and its location, confirm publication and check that rejected or suspended inventory is absent |
| Rehearse core journeys | Run applicant search/application, landlord decision, tenant repair and Office escalation. Optional test population is 60 properties, 150 rooms and 300 student identities, all synthetic |
| Operate and review | Track signup conversion, repair deadlines, help demand, availability, security incidents and feedback. Sponsor confirms whether to expand |

Tag the previous artifact and take a verified snapshot before cutover. If a release breaks a critical workflow, IT pauses writes and redeploys the previous compatible image. If rollback requires restore, compare recovery scope, preserve audit records and use the Office-approved fallback to reconcile intervening actions. Actual pilot recruitment, hosted rollout and restore evidence must be recorded separately.

## 18. Support and operations plan

*Proposed lead — DevOps lead and Office liaison.*

| Owner | Responsibilities and handover materials |
| --- | --- |
| University IT | Hosting, HTTPS, identity, SMTP, uptime monitoring, backup and restore, incident response. Receive release inventory, configuration reference, ownership and access register, monitoring links, recovery runbook and rehearsal evidence. |
| Student Housing Office | Verification, moderation, escalations, disputes, suspected scam reports and suspensions. Receive decision checklist, escalation queue guide, templates, audit workflow and landlord contact process. |
| Landlord / tenant guides | Landlord registers, uploads evidence, creates rooms and listings, responds to applications and records visits. Tenant signs in, searches, applies, reports a repair with a photo and confirms the fix. |

Propose Office support on working days 08:00–17:00 local time. Agree a separate IT contact for significant outages and privacy incidents, with 30-minute acknowledgment during supported hours if resourced. Monitor health, search latency and errors, job freshness, queue age, delivery failures, disk and backup age. Target 99% pilot availability and maintenance outside 08:00–22:00 local. An overdue urgent repair routes to the Office queue, where staff acknowledge, contact the landlord and document action. Log scams and disputes through the Office, restrict case details and record the reason and review path for suspension. Schedule a handover walkthrough and record IT and Office acceptance and remaining items.

## 19. Maintenance plan

*Proposed lead — Architect and DevOps lead.*

Propose weekly triage, a monthly maintenance release and urgent fixes for integrity or privacy incidents. Allocate a notional 120 h/year for the university pilot, with 42 h corrective, 32 h adaptive, 26 h preventive and 20 h for usability improvements. Allocate a further illustrative 96 h for city-wide discovery and preparation, including 24 h for Office and partner workflow/rules, 28 h for storage/load and database assessment, 24 h for privacy and identity changes, and 20 h for operational onboarding. City-wide deployment requires a separate scope decision. Add repair categories through controlled configuration, confirm mapping to metrics and escalation rules, then test display and routing.

Record actual known issues and their owners in [verification](VERIFICATION.md). Current readiness gaps include an approved hosted identity integration, a university-approved retention process, formal accessibility and cross-browser evidence, backup automation and pilot hosting validation. FR-12 and FR-15 await sponsor reprioritization.

## 20. Monitoring, control and closure

*Proposed lead — Project manager.*

| Checkpoint | Data to record | Status in this draft |
| --- | --- | --- |
| Week 7 | Baseline version, written TA feedback and actions | Team record pending |
| Sprints 1–3 | Demo date, completion by FR, PV/EV/AC, issue/risk log and revised forecast | Actual sprint records pending |
| Week 14 | Tagged build and tested configuration, test and defect summary, deployment outcome, acceptance/sign-offs, operational owners | See [verification](VERIFICATION.md) for supported checks. Formal acceptance and handover pending. |

Keep a change log with ID, baseline, decision, owner and date. Track issues by ID, impact, owner, action and due date. At closure, reconcile actual versus planned effort and scope, obtain sponsor acceptance and IT/Office receipt, transfer remaining items and record decisions. Retrospective prompts are whether the Week 7 gate exposed capacity/identity risks, whether increments improved stakeholder feedback, and what slowed repair/evidence work. Replace prompts with dated team lessons. Final submission is one PDF with the shared Git repository link, TA access, author names and AI appendix. Confirm course submission separately.

### Local build verification

The local demo passed 12 tests of housing rules, HTTP workflows and database restoration. A loopback run with 500 listings and 200 concurrent clients measured p95 search response times of 0.397 s for filtered search and 1.544 s for the full catalogue. This run excluded TLS and the external network. The verification record documents the combined coverage estimate, local frontend workflow harness and the evidence still needed for the university pilot. Approval, team authorship and actual pilot outcomes remain pending.

## Appendix A. AI use declaration

| Tool | Purpose and affected material | Group verification and changes |
| --- | --- | --- |
| OpenAI Codex (ChatGPT Work) | Read the supplied brief and drafted PMP text, tables, estimates, traceability and Mermaid design diagrams. AI also assisted MVP construction and verification work in the project session. | Group review and edits pending. Review technical claims against the versioned implementation and recorded tests. Replace role placeholders and estimates with verified team records where available. Add all other AI uses and describe the changes actually made. |
| OpenAI image generation | Produced illustrative housing imagery for the demo front end. | Review imagery and identify any replacements or edits before submission. |

The group is responsible for verifying and explaining the submitted work, including decisions, figures, source code and test evidence.
