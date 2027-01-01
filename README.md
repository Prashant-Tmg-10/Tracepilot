# TracePilot

### Reliable AI Job Execution & Incident Investigation Platform

TracePilot is a production-oriented backend platform designed to execute long-running AI workloads reliably.

It focuses on the engineering challenges behind AI execution infrastructure: background processing, worker failures, duplicate task delivery, execution ownership, idempotency, provider failures, and safe recovery.

Rather than executing expensive AI operations inside HTTP request handlers, TracePilot separates job creation, background execution, AI operation tracking, and result persistence.

**The goal:** Build reliable infrastructure that can execute, track, and recover long-running AI workloads without blindly duplicating expensive operations.

---

## 1. System Architecture

TracePilot separates HTTP request handling from background execution.

PostgreSQL acts as the source of truth, Redis transports Celery messages, and workers execute background jobs.

```mermaid
flowchart TD
    A["Client"] --> B["FastAPI"]
    B --> C[("PostgreSQL")]
    B --> D["Celery Task Dispatch"]
    D --> E[("Redis Broker")]
    E --> F["Celery Worker"]
    F --> G["Job Claim and Lease"]
    G --> H["Execute Background Work"]
    H --> I["Persist Results"]
    I --> C
    A --> J["Retrieve Job Status"]
    J --> B
```

### Core Components

| Component | Responsibility |
|---|---|
| FastAPI | HTTP API and request validation |
| PostgreSQL | Persistent job and operation state |
| Redis | Celery message broker |
| Celery | Background task execution |
| Workers | Execute and manage background work |
| SQLAlchemy | Database interaction |
| Alembic | Database schema migrations |
| Gemini | AI provider integration |

---

## 2. Job Execution Lifecycle

A Job represents one complete processing request.

The client does not need to wait for the entire background process to finish. It can retrieve the Job status independently.

```mermaid
sequenceDiagram
    autonumber
    participant Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Redis
    participant Worker as Celery Worker

    Client->>API: POST /jobs/create
    API->>DB: Create Job (PENDING)
    DB-->>API: Job ID
    API->>Redis: Dispatch task
    API-->>Client: Job ID + PENDING

    Redis->>Worker: Deliver task
    Worker->>DB: Claim Job
    DB-->>Worker: Ownership granted

    Worker->>Worker: Execute background work
    Worker->>DB: Save result + COMPLETED

    Client->>API: GET /jobs/get
    API->>DB: Retrieve Job
    DB-->>API: Current Job status
    API-->>Client: Job information
```

### Why background execution?

Executing long-running AI work inside an HTTP request can cause:

- Request timeouts.
- Long-held HTTP connections.
- Poor resource utilization.
- Difficult failure recovery.

Separating execution allows workers to process tasks independently of client requests.

---

## 3. Database Architecture

TracePilot separates the overall Job from individual execution attempts and AI operations.

```mermaid
erDiagram
    JOBS ||--o{ JOB_ATTEMPTS : has
    JOBS ||--o{ AI_OPERATIONS : contains

    JOBS {
        UUID id PK
        JSONB input_data
        ENUM status
        JSONB result
        INTEGER attempt_count
        UUID worker_id
        TIMESTAMP last_heartbeat_at
        TIMESTAMP lease_expires_at
        INTEGER fencing_token
    }

    JOB_ATTEMPTS {
        UUID id PK
        UUID job_id FK
        INTEGER attempt_number
        ENUM status
        UUID worker_id
        INTEGER fencing_token
    }

    AI_OPERATIONS {
        UUID id PK
        UUID job_id FK
        VARCHAR operation_type
        VARCHAR idempotency_key UK
        ENUM status
        VARCHAR provider_request_id
        JSONB result
        TIMESTAMP completed_at
    }
```

### Job

Represents the complete processing request.

Responsibilities:

- Store input data.
- Track overall status.
- Track execution attempts.
- Store final results.
- Maintain worker ownership.

### JobAttempt

Represents an individual attempt to execute a Job.

It preserves execution history, including worker identity, attempt number, status, and failure information.

### AIOperation

Represents an individual AI task belonging to a Job.

Examples:

- Document extraction.
- Summarization.
- Keyword generation.
- Classification.

Each operation has its own identity, idempotency key, execution status, provider information, and result.

---

## 4. AI Operation Architecture

A single Job can contain multiple AI operations.

The intended architecture allows independent operations to execute concurrently when their dependencies permit it.

For example, summarization and keyword generation can run simultaneously after extraction has completed.

```mermaid
flowchart TD
    A["Parent Job"] --> B["Extraction Operation"]
    B --> C["Extracted Data Persisted"]

    C --> D["Summarization Operation"]
    C --> E["Keyword Generation Operation"]

    D --> F[("PostgreSQL: Operation Results")]
    E --> F

    F --> G{"All Required Operations Succeeded?"}

    G -->|Yes| H["Parent Job COMPLETED"]
    G -->|No| I["Wait or Handle Failure"]
```

### Why separate AI operations?

Without individual operation tracking, a multi-step AI workflow becomes difficult to understand and recover.

Separate operation records allow TracePilot to:

- Track individual operation status.
- Persist results independently.
- Identify which operation failed.
- Prevent duplicate application-level execution.
- Support independent execution.
- Investigate provider failures.

**Implementation status:** AI operation tracking and the provider integration are implemented. Atomic operation claiming, operation-level recovery, and parallel execution are still in progress.

---

## 5. Reliability Engineering

Reliability is one of the central design goals of TracePilot.

### 5.1 Worker Leases and Heartbeats

A worker periodically renews its ownership of a Job.

Current configuration:

| Setting | Value |
|---|---:|
| Heartbeat interval | 10 seconds |
| Lease duration | 30 seconds |

If a worker stops renewing its lease, another execution can recover the expired Job.

Lease renewal checks:

- Job ID.
- Worker ID.
- Fencing token.
- Processing status.
- Existing lease validity.

This prevents an unrelated or outdated worker from renewing another worker's lease.

### 5.2 Fencing Tokens

A fencing token is a monotonically increasing ownership version.

Example:

```text
Worker A claims Job
Fencing token = 1

Worker A stops renewing its lease

Worker B recovers Job
Fencing token = 2

Worker A returns unexpectedly
```

Worker A must not be allowed to save its stale result.

The database checks the current fencing token before accepting completion.

This protects persistent state from stale workers.

### 5.3 Job Recovery Lifecycle

```mermaid
flowchart TD
    A["Worker claims Job"] --> B["Job PROCESSING"]
    B --> C["Heartbeat renews lease"]

    C --> D{"Lease valid?"}

    D -->|Yes| E["Continue execution"]
    E --> C

    D -->|No| F["Worker ownership lost"]
    F --> G["Lease expires"]

    G --> H["Another worker attempts recovery"]
    H --> I["New attempt + new fencing token"]
    I --> J["Execute Job again"]
```

Recovery must preserve execution history and prevent stale workers from overwriting newer results.

---

## 6. Idempotency and Duplicate Execution

Celery uses at-least-once delivery patterns, meaning a task may be delivered more than once.

TracePilot uses persistent operation identities and unique idempotency keys to recognize repeated requests.

### Intended operation execution flow

```mermaid
flowchart TD
    A["Receive AI Operation"] --> B["Find by Idempotency Key"]

    B --> C{"Existing Operation?"}

    C -->|No| D["Create Operation"]
    C -->|Yes| E["Inspect Existing Status"]

    D --> F["Attempt Atomic Claim"]
    E --> G{"Current Status"}

    G -->|SUCCEEDED| H["Return Saved Result"]
    G -->|PROCESSING| I["Do Not Submit Again"]
    G -->|UNKNOWN| J["Reconciliation Required"]
    G -->|PENDING| F

    F --> K{"Claim Successful?"}
    K -->|Yes| L["Execute Provider Request"]
    K -->|No| I
```

### Important distinction

Database-level idempotency and provider-side idempotency are different.

A unique idempotency key prevents duplicate operation records. Atomic claiming is required to prevent concurrent workers from both executing the same pending operation.

Passing an idempotency key to an AI provider does not automatically guarantee that the provider will suppress duplicate requests.

---

## 7. AI Provider Integration

TracePilot uses a provider abstraction to separate application execution logic from provider-specific implementation.

### Provider architecture

```mermaid
flowchart TD
    A["AI Operation Service"] --> B["BaseProvider Interface"]
    B --> C["Gemini Provider"]
    B --> D["Future Provider Adapter"]
    C --> E["Provider Response"]
    D --> E
    E --> F["Persist Operation Result"]
```

Current provider interface:

```python
class BaseProvider(ABC):

    @abstractmethod
    def submit_operation(
        self,
        input_data: dict,
        operation_type: str,
        idempotency_key: str
    ) -> ProviderResponse:
        pass

    @abstractmethod
    def get_operation_status(
        self,
        provider_request_id: str
    ) -> ProviderResponse:
        pass
```

The application communicates through a standardized response schema rather than depending directly on Gemini response structures.

The current Gemini integration supports synchronous AI execution and result persistence.

Asynchronous provider status polling remains future work.

---

## 8. AI Operation Failure Handling

TracePilot uses explicit operation states to represent different execution outcomes.

| Status | Meaning |
|---|---|
| PENDING | Operation has not started |
| PROCESSING | Operation is being executed |
| SUBMITTED | Provider accepted an asynchronous request |
| SUCCEEDED | Operation completed successfully |
| FAILED | Operation definitively failed |
| UNKNOWN | Outcome cannot currently be determined |

### Why UNKNOWN matters

Imagine a worker submits an AI request but experiences a network timeout.

The application does not know whether:

- The provider never received the request.
- The provider received and processed it.
- The provider completed it, but the response was lost.

Automatically retrying could cause duplicate provider execution and additional cost.

TracePilot therefore treats uncertain outcomes differently from definite failures.

Unknown outcomes require reconciliation rather than blind resubmission.

---

## 9. Architectural Decisions and Trade-offs

TracePilot is designed around explicit engineering decisions rather than choosing technologies simply because they are popular.

| Decision | Why | Trade-off |
|---|---|---|
| PostgreSQL as source of truth | Durable application state | Requires transaction management |
| Redis as broker | Efficient message transport | Messages are not permanent application state |
| Celery for background execution | Separates long-running work from HTTP requests | Adds distributed execution complexity |
| Job and JobAttempt separation | Preserves execution history | Requires consistent related-record updates |
| Worker leases | Detects abandoned execution ownership | Requires heartbeat and recovery logic |
| Fencing tokens | Rejects stale worker updates | Adds conditional database updates |
| Separate AI operation records | Supports multiple AI tasks per Job | More complex lifecycle management |
| Idempotency keys | Recognizes repeated operation requests | Does not guarantee provider-side deduplication |
| UNKNOWN status | Represents uncertain provider outcomes | Requires reconciliation workflows |
| Provider abstraction | Reduces coupling to one AI provider | Adds an abstraction layer to maintain |

### Why not execute AI work inside FastAPI?

Long-running execution can hold HTTP connections open and cause request timeouts.

Background workers allow execution to continue independently of the request lifecycle.

### Why not rely only on Redis?

Redis transports tasks, but PostgreSQL must remain the authoritative record of Job and AI operation state.

### Why fencing tokens instead of worker IDs alone?

Worker IDs identify ownership, but they cannot distinguish different generations of ownership.

Fencing tokens prevent an older worker from overwriting newer execution results.

---

## 10. API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/jobs/create` | Create a Job |
| GET | `/jobs/get?job_id={uuid}` | Retrieve a Job |

Example request:

```json
{
  "input_data": {
    "text": "Document content to process"
  }
}
```

The API creates a persistent Job record and returns its identifier and initial status.

---

## 11. Testing Strategy

TracePilot uses Pytest to validate application behavior and reliability.

Testing focuses on correctness and failure handling, not only successful requests.

Current test coverage includes:

- Job creation and retrieval.
- Missing Job handling.
- AI operation creation.
- Multiple AI operations belonging to one Job.
- Unique idempotency keys.
- Reusing existing operations.
- Saving operation results.
- Returning previously saved results.
- Provider success and failure handling.
- UNKNOWN operation outcomes.
- Provider exceptions.
- Job lease and ownership behavior.

Run tests:

```bash
pytest -v
```

Tests use a separate test database configuration and mock provider interactions where appropriate, avoiding unnecessary real AI API calls.

---

## 12. Project Status

### Implemented

- [x] FastAPI application and database integration.
- [x] PostgreSQL Job and JobAttempt models.
- [x] UUID-based Job identifiers.
- [x] Job creation and retrieval endpoints.
- [x] Alembic database migrations.
- [x] Separate test database configuration.
- [x] Automated API and service tests.
- [x] Celery and Redis background execution infrastructure.
- [x] Worker ownership and heartbeat mechanism.
- [x] Job lease expiration and recovery.
- [x] Fencing tokens for stale worker protection.
- [x] AI operation database model.
- [x] AI operation status management.
- [x] Persistent idempotency keys.
- [x] AI operation result persistence.
- [x] Provider abstraction.
- [x] Gemini provider integration.
- [x] Explicit handling of provider failures and uncertain outcomes.

### In Progress

- [ ] Atomic AI operation claiming.
- [ ] Operation-level worker ownership.
- [ ] AI operation leases, heartbeats, and fencing.
- [ ] Independent parallel execution of AI operations.
- [ ] Parent Job completion tracking across multiple operations.
- [ ] Operation-level crash recovery.

### Planned

- [ ] Dependency management between AI operations.
- [ ] Transactional outbox for reliable task dispatch.
- [ ] Provider reconciliation for uncertain outcomes.
- [ ] Controlled retry policies.
- [ ] AI execution cost and usage tracking.
- [ ] Incident investigation and execution diagnostics.
- [ ] Structured logging and observability.
- [ ] Docker-based deployment and production configuration.
- [ ] Performance and concurrency testing.

---

## 13. Engineering Goals

TracePilot is intended to demonstrate practical backend engineering skills:

- Designing reliable asynchronous systems.
- Understanding at-least-once message delivery.
- Managing concurrent database updates.
- Building idempotent execution workflows.
- Handling worker failures and stale ownership.
- Designing recoverable state machines.
- Integrating external AI providers.
- Testing failure scenarios.
- Making architectural trade-offs explicit.

The objective is not simply to build an application that calls an AI API.

It is to build infrastructure that can manage long-running AI work, preserve execution state, handle failures, and recover without blindly duplicating expensive operations.

---

**Project:** TracePilot  
**Repository:** [Prashant-Tmg-10/Tracepilot](https://github.com/Prashant-Tmg-10/Tracepilot)  
**Primary stack:** Python, FastAPI, PostgreSQL, SQLAlchemy, Celery, Redis, Pytest, Gemini