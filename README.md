# RentEase

A responsive student housing and maintenance application with a Python HTTP API and SQLite database. Demonstration accounts and listings are synthetic. This repository contains a course-project demonstration, not a production-ready university housing service.

## Run the demo

Python **3.12 or newer** is required. No additional Python packages are required.

```bash
python3 server.py --demo
```

On Windows, use `py -3 server.py --demo`. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The local database is created under `data/rentease.db`.

### Demo accounts

| Role | Account |
|---|---|
| Student | Choose Leen or Omar through the local university identity test provider on the sign-in screen |
| Verified landlord | `landlord@example.test` |
| Housing Office | `office@example.test` |
| Audit administrator | `admin@example.test` |

The three password-based demo accounts use the shared synthetic demo password documented in the source. Use demo accounts and synthetic information only.

## Main workflow

1. Sign in as Leen and find **The Olive Room**.
2. Submit a housing application for a suitable date range.
3. Sign in as the demo landlord and accept the application.
4. Submit an overlapping application as Omar to exercise the room-capacity rule.
5. As Leen, file a repair for the active tenancy.
6. As the landlord, schedule a visit, mark work started, and record a completion note.
7. As Leen, confirm the repair.
8. Use the Housing Office and administrator accounts to review permitted operational, notification, and audit workflows.

## Reproduce checks

Run the Python test suite:

```bash
python -m unittest -v
```

Other project checks:

```bash
python benchmark_search.py
python measure_coverage.py
python maintenance.py backup data/rentease.db backups/local.db
python maintenance.py restore backups/local.db data/restore-check.db
```

For the JavaScript workflow smoke test, start a fresh demo database:

```bash
python server.py --demo --port 8768 --database data/frontend-check.db
```

Then, in another terminal:

```bash
node test_frontend.cjs http://127.0.0.1:8768
```

The frontend smoke test requires Node.js 20 or newer.

## Docker

The included Dockerfile and Compose configuration provide a container-based demo:

```bash
docker compose up --build
```

## Project documentation

- [Project report](docs/REPORT.md)
- [Verification record](docs/VERIFICATION.md)

## Configuration and limitations

The bundled identity provider is a local test issuer for student demo accounts. A university-approved identity provider and account provisioning are required for a real pilot.

Optional email delivery uses environment variables such as `RENTEASE_SMTP_HOST`, `RENTEASE_SMTP_PORT`, `RENTEASE_SMTP_FROM`, `RENTEASE_SMTP_USER`, and `RENTEASE_SMTP_PASSWORD`. Configure real secrets in the host environment; do not commit them to the repository.

Non-demo launches require an HTTPS origin and a TLS reverse proxy. Use a fresh database and validate the operational and privacy controls before any real-world pilot.

**Disclaimer:** This is a course-project demonstration using synthetic accounts and data. It is not a production-ready housing platform.
