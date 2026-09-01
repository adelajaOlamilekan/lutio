# Lutio

**A secure electronic document management API for engineering projects and multi-organization collaboration.**

Lutio provides the backend infrastructure for managing technical documents across companies, departments, projects, and review teams. It brings document storage, revision history, controlled transmittals, review workflows, access control, and auditability into one system.

The project is designed for document-heavy environments where a file is not merely uploaded and downloaded: it moves through formal states, revisions, approvals, organizations, and accountable users.

## Why Lutio?

Engineering projects generate drawings, reports, specifications, and other controlled documents that must remain traceable throughout their lifecycle. Email threads and shared folders make it difficult to answer important questions:

- Which revision is current?
- Who transmitted or reviewed the document?
- Which organization and users may access it?
- What review decision was made?
- How did the document move from one state to another?
- Who viewed or changed it?

Lutio models these concerns explicitly and exposes them through a versioned REST API.

## Core Features

- **Project workspaces** — create projects, associate organizations, invite members, and assign project roles.
- **Organization management** — manage companies, sectors, departments, and organization membership.
- **Controlled document upload** — validate supported file types, generate structured references, and store file objects in Amazon S3.
- **Document versioning** — preserve revision history, identify the current version, and associate review codes with each revision.
- **Lifecycle tracking** — record formal document-state transitions and expose a chronological lifecycle history.
- **Document transmittals** — transmit document versions between organizations with explicit permissions and visibility scopes.
- **Granular authorization** — combine role-based permissions, project membership, organization boundaries, and document-level access grants.
- **Review collaboration** — create threaded comments, reply to discussions, resolve review threads, and export comments as CSV.
- **Secure authentication** — JWT access tokens, signup verification, password recovery, TOTP two-factor authentication, and backup-code support.
- **Asynchronous processing** — offload uploads, email delivery, transmittals, handovers, and review notifications to Celery workers.
- **Notifications and analytics** — track unread activity, recently viewed documents, and documents requiring user action.
- **Operational visibility** — health checks, task-status endpoints, worker monitoring through Flower, and optional Sentry tracing.

## Architecture

```mermaid
flowchart TD
    Client["Web or API client"] --> API["FastAPI application"]
    API --> DB[(PostgreSQL)]
    API --> Cache[(Redis)]
    API --> Storage["Amazon S3"]
    API --> Queue["Celery queue"]
    Queue --> Worker["Background workers"]
    Worker --> DB
    Worker --> Storage
    Worker --> Mail["Email service"]
    API --> Events["Soketi / Pusher events"]
````

| Component       | Responsibility                                                                                         |
| --------------- | ------------------------------------------------------------------------------------------------------ |
| FastAPI         | Authentication, authorization, validation, workflow orchestration, and REST endpoints                  |
| PostgreSQL      | Users, organizations, projects, document metadata, revisions, access grants, comments, and audit state |
| Amazon S3       | Original documents, generated thumbnails, and versioned file objects                                   |
| Redis           | Celery broker/result backend, caching, and notification state                                          |
| Celery          | Long-running document, notification, email, and transmittal work                                       |
| Soketi / Pusher | Real-time application events                                                                           |
| Sentry          | Optional error monitoring and request tracing                                                          |

## Document Lifecycle

A document is represented separately from its immutable versions. This gives workflows a stable document identity while preserving the exact file and metadata associated with every revision.

```mermaid
stateDiagram-v2
    [*] --> Uploading
    Uploading --> CurrentVersion: upload succeeds
    CurrentVersion --> InReview: submit
    InReview --> Reviewed: review code assigned
    Reviewed --> NextVersion: revision required
    NextVersion --> InReview: resubmit
    Reviewed --> Transmitted: share with organization
```

The system records state-history entries so lifecycle changes can be reconstructed for audit and reporting.

## Access-Control Model

Lutio applies authorization at several boundaries:

1. **System role** determines the user's broad capabilities.
2. **Organization membership** establishes the company and department context.
3. **Project membership** limits access to participating users and organizations.
4. **Document access grants** define receiver, permission, visibility, and edit rights.
5. **Transmittal state** controls whether shared access remains active or has been revoked.

This layered model prevents a simple authenticated-user check from accidentally exposing documents across organizational boundaries.

## Technology Stack

| Area                  | Technology                   |
| --------------------- | ---------------------------- |
| Language              | Python 3.10+                 |
| API                   | FastAPI, Pydantic, SQLModel  |
| Database              | PostgreSQL, Alembic, Psycopg |
| Background jobs       | Celery, Redis                |
| Object storage        | Amazon S3 / Boto3            |
| Authentication        | JWT, TOTP, encrypted secrets |
| Real-time events      | Soketi / Pusher              |
| Monitoring            | Sentry, Flower               |
| Quality               | Pytest, Ruff, MyPy, Coverage |
| Packaging and runtime | uv, Docker                   |

## API Domains

All application routes are served beneath `/api/v1`.

| Domain         | Supported operations                                                                   |
| -------------- | -------------------------------------------------------------------------------------- |
| Authentication | Login, OTP verification, password recovery, TOTP setup and confirmation                |
| Users          | Account creation, profile retrieval, profile updates, and administration               |
| Organizations  | Organization, sector, department, and membership management                            |
| Projects       | Project creation, invitations, membership, and participating organizations             |
| Documents      | Upload, list, retrieve, edit, version history, submission, lifecycle, and view logging |
| Transmittals   | Cross-organization transmission and received-document listing                          |
| Comments       | Review threads, replies, resolution, and CSV export                                    |
| Notifications  | User notifications, read/unread state, and bulk read operations                        |
| Analytics      | Work queues and recently viewed documents                                              |
| Operations     | Health checks, background-task status, and Sentry diagnostics                          |

Interactive OpenAPI documentation is available at `/docs` while the service is running.

## Project Structure

```text
lutio/
├── backend/
│   ├── app/
│   │   ├── api/              # API router, dependencies, and route handlers
│   │   ├── core/             # Configuration, security, access control, Redis
│   │   ├── crud/             # Data-access and domain operations
│   │   ├── models/           # SQLModel persistence models
│   │   ├── schema/           # Request and response schemas
│   │   ├── alembic/          # Database migrations
│   │   └── main.py           # FastAPI application entry point
│   ├── tests/                # Unit and API tests
│   ├── tasks.py              # Celery background jobs
│   ├── celery_app.py         # Worker configuration
│   ├── Dockerfile            # API container image
│   ├── Dockerfile.worker     # Worker container image
│   └── pyproject.toml        # Dependencies and tool configuration
├── scripts/                  # Build, test, deployment, and client scripts
├── development.md            # Development notes
├── deployment.md             # Deployment guide
└── docker-compose*.yml       # Container orchestration definitions
```

## Getting Started

### Prerequisites

* Python 3.10 or newer
* [uv](https://docs.astral.sh/uv/)
* PostgreSQL
* Redis
* An Amazon S3 bucket or compatible development configuration
* Poppler utilities for document preview generation

### 1. Clone the repository

```bash
git clone https://github.com/adelajaOlamilekan/lutio.git
cd lutio/backend
```

### 2. Install dependencies

```bash
uv sync
```

### 3. Configure the environment

The application reads its configuration from a `.env` file at the repository root. Create one and provide the required settings:

```dotenv
ENVIRONMENT=local
PROJECT_NAME=Lutio
SECRET_KEY=replace-with-a-secure-random-value
TOTP_ENC_KEY=replace-with-a-valid-encryption-key
OTP_PEPPER=replace-with-a-secure-random-value

BACKEND_CORS_ORIGINS=http://localhost:3000
FRONTEND_HOST=http://localhost:3000
FRONTEND_RESET_URL=http://localhost:3000/reset-password

POSTGRES_SERVER=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=lutio

REDIS_HOST=localhost
REDIS_PORT=6379

AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_REGION=your-region
ASSETS_BUCKET=your-document-bucket
BUCKET_URL_TTL=3600

SOKETI_APP_ID=lutio
SOKETI_APP_KEY=replace-me
SOKETI_APP_SECRET=replace-me
SOKETI_HOST=localhost
SOKETI_PORT=6001
SOKETI_SCHEME=http
SOKETI_USE_SSL=false

FIRST_SUPERUSER=admin@example.com
FIRST_SUPERUSER_PASSWORD=replace-with-a-secure-password
```

Add SMTP settings if you want the application to send verification, invitation, transmittal, and password-recovery emails.

> Never commit real credentials or production secrets to source control.

### 4. Prepare the database

```bash
uv run alembic upgrade head
uv run python app/initial_data.py
```

### 5. Start the API

```bash
uv run fastapi dev app/main.py
```

Open:

* API: [http://localhost:8000](http://localhost:8000)
* Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
* OpenAPI schema: [http://localhost:8000/api/v1/openapi.json](http://localhost:8000/api/v1/openapi.json)

### 6. Start a worker

In a second terminal:

```bash
uv run celery -A celery_app worker --loglevel=info
```

Optional worker monitoring:

```bash
uv run celery -A celery_app flower --port=5555
```

## Testing and Code Quality

```bash
uv run pytest
uv run ruff check .
uv run mypy app
```

Generate a coverage report:

```bash
uv run coverage run -m pytest
uv run coverage report
```

## Reliability and Security Considerations

The codebase separates user-facing API work from long-running background operations, maintains database-backed workflow state, and preserves document versions instead of overwriting history. These choices support recovery and auditability when storage, workers, email delivery, or client connections fail.

Production deployments should additionally enforce:

* Private S3 buckets with short-lived signed URLs
* Least-privilege IAM policies
* Strict CORS configuration
* TLS at the reverse proxy
* Encrypted secrets and regular key rotation
* Database backups and tested restoration procedures
* Queue-depth, task-failure, API-latency, and storage-error monitoring
* Bounded retries and idempotency for every background task
* Malware scanning and file-integrity validation for uploads
* Retention policies for documents, audit records, and soft-deleted data

## Deployment

The repository includes Docker images and deployment scripts for the API and worker processes. See [deployment.md](deployment.md) for the current deployment notes and reverse-proxy setup.

Before deploying:

1. Replace every placeholder secret.
2. Restrict the permitted CORS origins.
3. Configure PostgreSQL, Redis, S3, email, and Soketi.
4. Apply all database migrations.
5. Start the API and background workers.
6. Verify `/api/v1/utils/health-check`.
7. Configure monitoring and alerts.

## Engineering Focus

Lutio explores the backend concerns behind controlled enterprise information systems:

* Multi-organization data isolation
* Authorization across overlapping scopes
* Explicit workflow and state transitions
* Immutable revision history
* Asynchronous, failure-aware processing
* Secure object storage
* Auditability and operational visibility

The central engineering question is not simply **“Where do we store a document?”** It is:

> **How do we preserve the document's identity, history, permissions, and accountability as it moves between people, organizations, and formal review states?**

## License

This project is licensed under the terms in [LICENSE](LICENSE).
