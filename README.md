# TracePilot

**Reliable AI Job Execution & Incident Investigation Platform**

TracePilot is a backend project focused on building reliable infrastructure for long-running AI tasks. It aims to help developers manage job execution, track failures, investigate incidents, and recover safely from execution problems.

## Tech Stack

- **Backend:** FastAPI
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy
- **Migrations:** Alembic
- **Testing:** Pytest, FastAPI TestClient
- **Coming next:** Celery, Redis

## Implemented Features

### Phase 1 — Basic Job Management (Completed)

- PostgreSQL database integration.
- SQLAlchemy models for jobs and job attempts.
- UUID-based job identifiers.
- Job and attempt status management.
- Database migrations using Alembic.
- Create job API endpoint.
- Retrieve job API endpoint.
- Pydantic request and response schemas.
- Separate test database configuration.
- Automated API tests.

### API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/jobs/create` | Create a new job |
| GET | `/jobs/get?job_id={uuid}` | Retrieve a job by ID |

### Tests

Currently passing: **3 API tests**

- Job creation.
- Retrieving an existing job.
- Handling nonexistent jobs with HTTP 404.

Run tests:

```bash
pytest -v
```

## Project Roadmap

- [x] Phase 1: Basic job management and database integration.
- [ ] Phase 2: Background execution using Celery and Redis.
- [ ] Phase 3: Retry handling, idempotency, and execution reliability.
- [ ] Phase 4: AI integration, validation, and cost controls.
- [ ] Phase 5: Incident investigation and diagnostics.
- [ ] Phase 6: Production readiness, observability, and deployment.

## Current Development Status

Phase 1 is complete. The next milestone is implementing asynchronous background job execution with dedicated workers and Redis-backed task queues.