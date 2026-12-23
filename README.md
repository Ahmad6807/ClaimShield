# ClaimShield AI Backend

FastAPI backend for consumer warranty claims. A user can register, create a
case, upload a receipt and denial letter, get OCR with PII redaction, generate a
versioned, citation-checked demand letter, prepare court forms, mail documents
by certified post, upload the company's reply for AI analysis, and inspect
aggregate denial patterns. Every critical action is written to an
append-only audit trail.

V2 adds the escalation, fulfillment and analytics surface under `/api/v2`.
Live Stripe, Lob and LLM integrations are configurable; the default development
providers are deterministic offline stubs.

V3 is the production-hardening phase and adds `/api/v3`: Stripe SetupIntents
with 3DS, Stripe Customers and off-session mail charges, a `mail_charges`
ledger, S3 presigned URLs for live Lob mail, an `LLMRouter` with retries and
provider fallback, an admin court-form ops pipeline (upload, map, preview,
verify) and PostgreSQL materialized views refreshed hourly. Docker Compose now
runs PgBouncer, and pgvector uses an HNSW index.

V4 adds `/api/v4`: the email negotiation agent with a classifier, strategy,
draft and guardrail state machine, court e-filing validation and submission,
B2B organizations with API keys and case listing, and class-action lead
routing. V5 adds production hardening: Redis-backed rate limiting, raw-upload
retention purge, a UPL acknowledgement on the frontend and a CI workflow.

The Next.js frontend in `frontend/` covers login and registration, the case
dashboard, the full case workflow (documents, demand letter, court forms,
certified mail, company responses, e-filing, negotiation), payments with
Stripe Elements, analytics and an admin portal.

> ClaimShield AI is not a law firm and does not provide legal advice. Generated
> letters are drafts and must be reviewed by a licensed attorney in the
> relevant jurisdiction before use.

## What is implemented

| Area | Status |
|---|---|
| JWT auth (register, login, refresh, logout, RBAC) | Done |
| Case CRUD, ownership checks, validated state machine | Done |
| Receipt/denial upload to local or encrypted S3 storage | Done |
| Async OCR (local PDF/Tesseract or AWS Textract) | Done |
| PII redaction (SSN and Luhn-valid card numbers) | Done |
| Audit logging and 90-day/7-year retention purge | Done |
| pgvector legal knowledge base + seed corpus | Done |
| RAG demand-letter generation (OpenAI/Anthropic/stub) | Done |
| Citation verification, disclaimer injection, PDF render | Done |
| Celery processing with retry/backoff + local background mode | Done |
| SendGrid and DocuSign integration adapters + webhooks | Done (Phase 2 wiring) |
| V2 court-form registry, ZIP eligibility, AcroForm fill, PDF sanitization | Done |
| V2 Stripe manual-capture authorization + idempotent mail requests | Done (stub by default) |
| V2 Lob address verification, certified mail, tracking webhooks | Done (stub by default) |
| V2 company-response OCR, classification, counter-draft, human review | Done |
| V2 denial-pattern analytics, nightly refresh, class-action candidates | Done |
| Legal-hold retention protection for court/mail/response records | Done |
| V3 Stripe SetupIntents + 3DS card collection, saved cards, mail-charge ledger | Done (stub by default) |
| V3 S3 presigned URL endpoint + bucket hardening script | Done |
| V3 LLM router: cheap extraction, high-reasoning drafting, retry + fallback | Done |
| V3 court-form ops: upload, AcroField extraction, JSONB mapping, preview, VERIFIED | Done |
| V3 materialized views, hourly concurrent refresh, HNSW pgvector index | Done |
| V3 PgBouncer and secrets loading in Docker Compose | Done |
| V4 email negotiation agent with approval gate | Done (stub offline) |
| V4 court e-filing validation, submit and status | Done (stub by default) |
| V4 B2B organizations, API keys and org case list | Done |
| V4 class-action leads, webhook, transfer and opt-in status | Done |
| V5 Redis rate limiting, raw-upload retention purge, CI workflow | Done |
| Next.js frontend: auth, cases, payments, analytics, admin | Done (build verified) |
| Test suite | 84 tests |

Default development providers are offline: local storage, local OCR, and a
deterministic letter generator. The complete pipeline runs with no cloud keys.

## Architecture

```
Client
  |
  v
FastAPI (app/main.py)
  |-- PostgreSQL + pgvector   users, cases, documents, letters, audit, legal knowledge
  |-- Redis                   Celery broker/result backend, token denylist
  |-- S3 or local disk        private uploaded files and generated PDFs
  |
  +--> TASK_MODE=local  ----> Starlette BackgroundTasks (no Redis required)
  |
  +--> TASK_MODE=celery ----> Celery worker
                                |-- OCR: local/Tesseract or Textract
                                |-- AI:  retrieval -> LLM -> verification -> PDF
                                +-- cleanup: retention purge (Celery beat)
```

## Quick start with Docker

Docker runs PostgreSQL 16 with pgvector, Redis, migrations, the API, a Celery
worker, and Celery beat.

```bash
cp .env.example .env
# Replace SECRET_KEY and WEBHOOK_SECRET in .env before any shared deployment.
openssl rand -hex 32

docker compose up --build
docker compose exec api python -m scripts.seed_legal_knowledge
docker compose exec api python -m scripts.seed_court_forms
```

Compose runs PostgreSQL 16 + pgvector, **PgBouncer** (`:6432`), Redis, the API,
workers and beat. The API and workers connect through PgBouncer with
`prepare_threshold=0`; Alembic connects directly to PostgreSQL. When S3 is
configured, harden the bucket once:

```bash
python -m scripts.configure_s3 --dry-run
python -m scripts.configure_s3
```

For staging/production, fetch secrets from AWS Secrets Manager instead of a
committed file:

```bash
SECRET_ID=claimshield/prod python -m scripts.load_secrets --output .env.runtime
docker compose --env-file .env.runtime up -d
```

- API docs: <http://localhost:8000/docs>
- Liveness: `GET /health`
- Readiness: `GET /health/ready`

The `migrate` service runs `alembic upgrade head` before the API and workers
start. `.env` is required by Compose; create it from `.env.example` first.

### Five-minute API walkthrough

```bash
BASE=http://localhost:8000/api/v1

# 1. Register and log in.
curl -s -X POST $BASE/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123","full_name":"Demo Consumer","state_jurisdiction":"CA"}'

TOKEN=$(curl -s -X POST $BASE/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","password":"password123"}' | python -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

AUTH="Authorization: Bearer $TOKEN"

# 2. Create a case.
CASE=$(curl -s -X POST $BASE/cases -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"item_description":"Refrigerator","company_name":"Acme Appliances","item_category":"Appliances","claim_amount":"1899.00","denial_reason":"Warranty expired"}' \
  | python -c 'import sys,json; print(json.load(sys.stdin)["id"])')

# 3. Upload both required documents (uploads are 202 and processed async).
curl -s -X POST $BASE/cases/$CASE/documents -H "$AUTH" \
  -F document_type=RECEIPT -F file=@receipt.pdf
curl -s -X POST $BASE/cases/$CASE/documents -H "$AUTH" \
  -F document_type=DENIAL_LETTER -F file=@denial-letter.pdf

# 4. Poll the case until status is READY_FOR_REVIEW.
curl -s $BASE/cases/$CASE -H "$AUTH"

# 5. Generate and retrieve the demand letter.
curl -s -X POST $BASE/cases/$CASE/generate-letter -H "$AUTH" \
  -H 'Content-Type: application/json' -d '{"tone":"firm"}'
curl -s $BASE/cases/$CASE/generated-letter -H "$AUTH"
curl -s $BASE/cases/$CASE/generated-letter/pdf -H "$AUTH" -o demand-letter.pdf
```

In Docker, generation runs on Celery. Poll the returned `task_id` at
`GET /api/v1/tasks/{task_id}`, then fetch the letter.

## Local development

Requires Python 3.11+ (the Docker image uses 3.12; the suite was verified on
3.14). Image OCR additionally needs the Tesseract binary (`tesseract-ocr` on
Debian/Ubuntu, or the UB Mannheim installer on Windows). PDF text extraction
does not require it.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements-dev.txt

cp .env.example .env
```

### Option A: zero-dependency SQLite (fastest)

Edit `.env` so it contains:

```dotenv
DATABASE_URL=sqlite+aiosqlite:///./claimshield.db
REDIS_ENABLED=false
TASK_MODE=local
STORAGE_BACKEND=local
OCR_PROVIDER=local
LLM_PROVIDER=stub
```

Then:

```bash
python -m scripts.init_db
python -m scripts.seed_legal_knowledge
python -m scripts.seed_court_forms
uvicorn app.main:app --reload
```

`seed_court_forms` installs **demo** AcroForm templates for five courts. They are
not official court forms and must be replaced through the admin API before any
real filing.

SQLite is for local development and tests. It uses keyword retrieval instead of
pgvector and does not exercise the PostgreSQL migration path.

### Option B: PostgreSQL + pgvector

Point `DATABASE_URL` at PostgreSQL 15+ with the `vector` extension available,
then run the authoritative migration:

```bash
alembic upgrade head
python -m scripts.seed_legal_knowledge
uvicorn app.main:app --reload
```

The migration creates the vector extension, all tables, indexes, and the
IVFFlat embedding index. pgvector retrieval activates automatically when
embeddings exist.

### Celery mode

Set `REDIS_ENABLED=true` and `TASK_MODE=celery`, then run:

```bash
celery -A app.tasks.celery_app.celery_app worker \
  --loglevel=info --concurrency=2 -Q claimshield,claimshield.maintenance
celery -A app.tasks.celery_app.celery_app beat --loglevel=info
```

Beat runs the retention cleanup at 03:00 UTC. `TASK_MODE=local` runs document
and letter work in Starlette background tasks after the response is sent; it is
appropriate for development, not for multi-instance production.

### Promote an admin

RBAC is enforced; there is intentionally no public endpoint to grant admin.
Use a controlled database update:

```sql
UPDATE users SET role = 'ADMIN' WHERE email = 'ops@example.com';
```

## API overview

Base path: `/api/v1`. Full request/response schemas are in `/docs`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account |
| POST | `/auth/login` | Issue access + refresh JWT |
| POST | `/auth/refresh` | Rotate refresh token |
| POST | `/auth/logout` | Revoke all tokens for the account |
| GET | `/auth/me` | Current profile |
| POST | `/cases` | Create case (DRAFT) |
| GET | `/cases?page=&per_page=&status=` | List own cases (admins see all) |
| GET | `/cases/{id}` | Case detail with documents |
| PATCH | `/cases/{id}` | Update editable case fields |
| DELETE | `/cases/{id}` | Soft-delete draft/ready case |
| POST | `/cases/{id}/transition` | Request a user-allowed state change |
| POST | `/cases/{id}/documents` | Multipart receipt/denial upload (202) |
| GET | `/cases/{id}/documents` | List documents |
| GET | `/cases/{id}/documents/{doc_id}` | OCR result and status |
| GET | `/cases/{id}/documents/{doc_id}/download` | Original file |
| POST | `/cases/{id}/generate-letter` | Queue letter generation (202) |
| GET | `/cases/{id}/generated-letter` | Latest letter version |
| GET | `/cases/{id}/generated-letter/pdf` | Rendered PDF |
| GET | `/tasks/{task_id}` | Poll document/letter task |
| POST | `/webhooks/docusign` | Envelope completion → SIGNED |
| POST | `/webhooks/sendgrid` | Delivery event audit |
| GET | `/health`, `/health/ready` | Liveness / DB + Redis readiness |

Errors use a stable envelope:

```json
{"error": {"code": "conflict", "message": "…", "details": {}}}
```

### V2 API (`/api/v2`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/cases/{id}/eligible-courts` | Map case ZIP/amount to pilot courts and forms |
| POST | `/cases/{id}/generate-court-forms` | Queue court-form filling (202) |
| GET | `/cases/{id}/court-forms` | Generated artifacts, warnings, status |
| GET | `/cases/{id}/court-forms/{form_id}/download` | Filled PDF (field-preserving) |
| POST | `/admin/court-forms` | Admin upload of a versioned official template |
| POST | `/admin/court-forms/versions/{id}/approve` | Approve a template version |
| POST | `/addresses` | Verify and save a mailing address |
| POST | `/payment-methods` | Save a provider payment-method token |
| POST | `/cases/{id}/mail/quote` | Server-priced certified-mail quote |
| POST | `/cases/{id}/mail` | Authorize payment and queue physical mail (202) |
| GET | `/cases/{id}/mail/{batch_id}/tracking` | Internal and USPS tracking state |
| POST | `/webhooks/lob` | Signed Lob delivery/return events |
| POST | `/webhooks/stripe` | Signed payment events |
| POST | `/cases/{id}/responses` | Upload the company's reply (202) |
| GET | `/cases/{id}/responses/{response_id}/strategy` | Classification, strategy, counter-draft |
| POST | `/admin/responses/{id}/analyses/{analysis_id}/review` | Human review decision |
| GET | `/analytics/bad-actors` | Aggregate reported-denial leaderboard |
| GET | `/analytics/patterns?company=` | Denial breakdown for one company |
| POST | `/admin/analytics/refresh` | Queue a nightly-style aggregation |
| GET | `/tasks/{task_id}` | Poll court-form, mail, response or analytics work |

`POST /cases/{id}/mail` requires an `Idempotency-Key` header. Court forms and
counter-drafts are never filed or sent automatically; the generated cover page
and counter-draft carry an explicit not-legal-advice notice.

### V3 API (`/api/v3`)

| Method | Path | Purpose |
|---|---|---|
| POST | `/payments/setup-intent` | Create a SetupIntent; return `client_secret` for Stripe Elements |
| POST | `/payments/payment-methods` | Attach the card after Stripe handles any 3DS step |
| GET | `/payments/payment-methods` | List saved cards (brand + last4 only) |
| POST | `/payments/mail-charges` | Charge the saved card for a mail batch (idempotent) |
| GET | `/cases/{id}/mail-charges` | Charge ledger for a case |
| POST | `/webhooks/stripe` | Signed `setup_intent.*` / `payment_intent.*` events |
| GET | `/storage/presigned-url/{id}` | One-hour private S3 URL for Lob |
| POST | `/admin/court-forms/upload` | Upload an official PDF and extract AcroFields |
| GET | `/admin/court-forms/{id}/fields` | Extracted fields plus the current mapping |
| PUT | `/admin/court-forms/{id}/mapping` | Save the JSONB field mapping |
| GET | `/admin/court-forms/{id}/preview` | Fill with sample data for visual review |
| POST | `/admin/court-forms/{id}/verify` | Move DRAFT → VERIFIED (public use) |
| GET | `/admin/court-forms/{id}/versions` | Version and review-state history |
| GET | `/analytics/patterns` | Denial patterns from `mv_denial_patterns` |
| GET | `/analytics/leaderboard` | Company leaderboard from `mv_company_leaderboard` |
| POST | `/admin/analytics/materialized-views/refresh` | Queue a concurrent refresh |
| GET | `/admin/analytics/materialized-views` | Refresh mode and row counts |
| GET | `/tasks/{task_id}` | Poll `analytics-views-refresh` |

Card data never touches the backend: Stripe Elements collects it, Stripe
handles 3DS, and only `pm_...` ids and SetupIntent client secrets pass through
the API. `POST /payments/mail-charges` requires an `Idempotency-Key`; the same
key returns the same ledger row and the same Stripe charge.

## Case state machine

```
DRAFT ──upload──> PROCESSING_DOCS ──all processed──> READY_FOR_REVIEW
  │                     │                                  │
  └──── CLOSED          └──── CLOSED                       ├──> SIGNED ──> SENT
                                                           │       │        │
                                                           └─ CLOSED        ├─> AWAITING_RESPONSE
                                                                            ├─> ESCALATED
                                                                            └─> CLOSED
AWAITING_RESPONSE <──> ESCALATED
        │                    │
        └──────> RESPONSE_RECEIVED ──> SETTLED ──> CLOSED
```

Rules enforced in `app/services/case_service.py`:

- Only transitions in the allowlist are accepted.
- Clients cannot set `PROCESSING_DOCS` or `READY_FOR_REVIEW`; those belong to
  the document worker.
- `READY_FOR_REVIEW` requires every uploaded document to be processed.
- `SIGNED` requires a generated demand letter and no unprocessed documents.
- Editing is locked once a case is `SIGNED`, `SENT`, `AWAITING_RESPONSE`,
  `ESCALATED`, or `CLOSED`.
- `READY_FOR_REVIEW` means all uploaded documents finished processing. Letter
  generation additionally requires one processed receipt **and** one processed
  denial letter.
- Deleting a case is a soft delete; storage and rows are purged after the
  retention window.

## Document pipeline

1. Validate MIME type, magic bytes, size (default 15 MB), and non-empty content.
2. Store privately (local disk or S3 with SSE-AES256).
3. Insert a document row with SHA-256 integrity hash and audit the upload.
4. Move the case to `PROCESSING_DOCS`.
5. Worker downloads the file, extracts text (PDF/Tesseract/Textract), redacts
   SSNs and Luhn-valid card numbers, and stores **only the redacted text**.
6. When all non-failed documents are processed, the case advances to
   `READY_FOR_REVIEW`; failures are recorded on the document and audited and
   are shown to the user. A terminal failure does not block the case once the
   required receipt and denial letter have processed successfully.
7. Celery retries document tasks up to three times with exponential backoff and
   jitter. Local mode records the failure without retrying.

Raw uploaded files retain their original PII; they are private and access is
owner/admin-only. Redaction applies to the extracted text used by the app and
the LLM.

## V2 court forms, mail, responses and analytics

### Court-form engine

- Templates are versioned (`court_forms` + `court_form_versions`) with a source
  URL, checksum, page count, effective date and review state. The V3 ops
  pipeline adds `DRAFT → VERIFIED`; the public API accepts VERIFIED (and legacy
  APPROVED) versions only.
- Only admin-uploaded, approved AcroForm PDFs are filled. Scanned/XFA forms are
  rejected with a review error instead of being overlaid silently.
- On ingestion the PDF is rewritten to strip JavaScript, `/OpenAction`, `/AA`,
  `/Launch`, embedded files and non-widget annotation actions.
- Generation maps case/user/address fields through the version's JSON mapping,
  fills AcroFields with `pypdf`, and prepends a separate disclaimer cover page.
- The stored artifact stays field-preserving; missing/overflowing required
  values route the artifact to `NEEDS_REVIEW` rather than silently producing a
  bad filing.
- ZIP/county/amount rules select pilot courts. Multiple courts can be returned
  when a ZIP spans counties; the client must choose.

### Physical mail

- Addresses are verified through the configured provider before they can be
  used; the verified form and a snapshot are stored on the mail batch.
- Quote pricing is server-side. Mail requires consent, a saved payment-method
  token, a verified recipient/return address and an `Idempotency-Key`.
- Stripe uses a **manual-capture** PaymentIntent: authorize, submit to Lob,
  capture on acceptance; cancel/refund if submission fails. The default `stub`
  provider exercises the same state machine offline.
- Duplicate webhooks are deduplicated in `webhook_events`. Lob events update
  `IN_TRANSIT`, `DELIVERED`, `RETURNED` or `FAILED`; unknown events are ignored.
- Per-user daily limits, a global monthly budget and a provider abstraction
  limit physical-mail abuse.
- Live Lob requires HTTPS-accessible PDFs. Configure `STORAGE_BACKEND=s3` so
  the service can issue a short-lived presigned URL; local storage is for the
  stub provider and development only.

### Inbound company responses

- Uploads reuse the OCR/PII-redaction pipeline but are stored as a separate
  `COMPANY_RESPONSE` document and do not unlock case editing.
- The deterministic stub classifies full denial, partial offer, stall tactic,
  request for information, acceptance or mixed; extracts offer amount and
  deadline; retrieves legal sources; and drafts a counter-response.
- A configured LLM can replace the stub, but every analysis is versioned with
  model/prompt metadata. Low confidence is flagged, and every draft is
  `PENDING` until an admin records an approve/reject decision.
- Counter-drafts are never sent automatically.

### V3 billing, fulfillment and operations

- **Payments**: `POST /api/v3/payments/setup-intent` creates a Stripe Customer
  (stored in `stripe_customers`) and a SetupIntent. The client completes 3DS
  with Stripe Elements, then posts the `pm_...` id; the backend attaches it and
  stores only brand/last4. `POST /api/v3/payments/mail-charges` charges the
  saved card off-session for the batch price and writes a `mail_charges` row.
- **Fulfillment**: generated PDFs stay in a private S3 bucket. Mail submission
  asks the storage service for a presigned URL (default one hour) and passes it
  to Lob. Both Stripe and Lob calls send idempotency keys.
- **LLM routing**: `app/services/llm_router.py` sends extraction/classification
  to a cheap model and drafting to a high-reasoning model. Each provider is
  retried with exponential backoff; after exhaustion the router switches to the
  other provider. Every attempt is logged with task, provider and model.
- **Court-form ops**: admins upload a PDF, the backend extracts AcroFields,
  saves a JSONB mapping, renders a sample-filled preview and marks the version
  VERIFIED. Real customer generation ignores unverified versions.
- **Database scaling**: analytics reads use PostgreSQL materialized views.
  Celery Beat refreshes them hourly with `REFRESH MATERIALIZED VIEW
  CONCURRENTLY`; pgvector uses HNSW. SQLite falls back to app aggregation.

### Analytics

- A Celery Beat job aggregates non-draft cases into `denial_patterns` daily.
  Read endpoints only touch the summary table, not the transactional query
  path.
- Company names and denial reasons are normalized deterministically before
  aggregation, so subtle wording differences group correctly without an LLM at
  query time.
- Rows are hidden until the configured distinct-user and incident thresholds
  are met. Class-action candidates are internal flags/notifications, not a
  public webhook or legal determination.
- V1 retention now skips cases with a legal hold or any court-form, mail or
  company-response artifact.

## AI generation

- Retrieval filters `legal_knowledge` by US + the user's state. With an OpenAI
  key, embeddings are used and PostgreSQL performs cosine-distance search;
  otherwise a deterministic keyword ranking is used.
- Seeded corpus: `scripts/data/legal_knowledge.json` (12 summaries covering
  Magnuson-Moss, UCC Article 2, FTC Act, California, New York, Texas, and small
  claims). These are illustrative summaries — have counsel review any corpus
  used in production.
- Providers: `stub` (offline template), `openai`, `anthropic`. Temperature
  defaults to 0.1.
- Safety controls: document text is delimited as untrusted evidence; the model
  may cite only supplied sources; federal and state citations are checked
  against retrieved sources; the legal disclaimer is injected if absent.
- Versions are immutable per case (`case_id`, `version` unique). PDFs are stored
  privately and rendered on demand if the object is missing.
- Generation is allowed only in `READY_FOR_REVIEW`, with both document types
  processed.

The stub generator is deterministic and cites only seeded sources. It exists so
the product can be exercised end-to-end offline; it is not a substitute for the
provider-backed path.

## Audit and retention

Audited actions include registration/login/logout, case CRUD and status changes,
uploads, OCR success/failure, downloads, letter generation success/failure,
webhooks, and retention purges. Audit metadata is JSON; PII is not copied into
it.

- Soft-deleted cases and documents are purged after
  `SOFT_DELETE_RETENTION_DAYS` (default 90), including stored files.
- Audit logs older than `AUDIT_RETENTION_DAYS` (default 2555, ~7 years) are
  purged by the same scheduled job.
- Application code never updates audit rows, but this is not database-enforced;
  add a restricted DB role or trigger if you need a hard append-only guarantee.

## Configuration

All settings are environment-driven (`app/config.py`). Key values:

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `development` | `production` enforces strong secrets and Celery |
| `SECRET_KEY` | dev-only | JWT signing; ≥32 bytes in production |
| `WEBHOOK_SECRET` | dev-only | Shared secret for webhook handlers |
| `DATABASE_URL` | PostgreSQL DSN | `postgresql+psycopg://…` in production |
| `REDIS_URL` / `REDIS_ENABLED` | localhost / true | Optional in local mode |
| `TASK_MODE` | `local` | `local` or `celery` |
| `STORAGE_BACKEND` | `local` | `local` or `s3` |
| `OCR_PROVIDER` | `local` | `local` or `textract` |
| `LLM_PROVIDER` | `stub` | `stub`, `openai`, `anthropic` |
| `OPENAI_API_KEY` | empty | Enables embeddings + OpenAI letters |
| `ANTHROPIC_API_KEY` | empty | Enables Claude letters |
| `S3_BUCKET_NAME` | empty | Required for S3 storage |
| `MAX_UPLOAD_SIZE_MB` | 15 | Enforced while streaming |
| `SOFT_DELETE_RETENTION_DAYS` | 90 | Cleanup window |
| `AUDIT_RETENTION_DAYS` | 2555 | Audit retention |
| `SENTRY_DSN` | empty | Optional error reporting |
| `PAYMENT_PROVIDER` | `stub` | `stub` or `stripe`; Stripe requires a secret key |
| `STRIPE_WEBHOOK_SECRET` | empty | Verifies `/api/v2/webhooks/stripe` |
| `MAIL_PROVIDER` | `stub` | `stub` or `lob`; Lob requires an API key |
| `LOB_WEBHOOK_SECRET` | empty | Verifies `/api/v2/webhooks/lob` |
| `MAIL_DAILY_LIMIT` | 3 | Per-user certified-mail requests per day |
| `MAIL_GLOBAL_MONTHLY_BUDGET_CENTS` | 50000 | Global mail spend cap |
| `ANALYTICS_MIN_DISTINCT_USERS` | 50 | Leaderboard privacy threshold |
| `ANALYTICS_MIN_INCIDENTS` | 50 | Pattern threshold |
| `COURT_FORM_REQUIRE_REVIEW` | true | Route warning-bearing forms to review |
| `S3_PRESIGN_TTL_SECONDS` | 3600 | Presigned PDF lifetime for Lob |
| `S3_CORS_ALLOWED_ORIGINS` | Lob origins | Bucket CORS GET/HEAD origins |
| `STRIPE_SETUP_INTENT_USAGE` | `off_session` | Card saved for later mail charges |
| `MAIL_CHARGE_ENABLED` | true | Allow off-session mail charges |
| `LLM_EXTRACTION_PROVIDER` / `_MODEL` | openai / gpt-4o-mini | Cheap extraction route |
| `LLM_DRAFTING_PROVIDER` / `_MODEL` | anthropic / claude-3-5-sonnet-latest | Legal drafting route |
| `LLM_MAX_ATTEMPTS` | 3 | Retries per provider before fallback |
| `LLM_FALLBACK_ENABLED` | true | Switch provider on repeated failure |
| `ANALYTICS_USE_MATERIALIZED_VIEWS` | true | Use PostgreSQL views for reads |

See [`.env.example`](.env.example) for the complete list.

### Frontend environment

| Variable | Default | Notes |
|---|---|---|
| `API_PROXY_TARGET` | `http://localhost:8000` | Backend origin that `/api/*` rewrites to. Set at build time for the Docker image. |
| `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` | empty | Enables the Stripe Elements card form on `/payments`. Without it, `/payments` accepts a test `pm_...` id for stub mode. |
| `SES_INBOUND_SECRET` | empty | Required in production. HMAC secret for the inbound email webhook. |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
pytest --cov=app --cov-report=term-missing
```

The suite uses an isolated SQLite database, local file storage, local text
extraction, and stub payment/mail/AI providers. It makes no external network
calls; Stripe, Lob, OpenAI and Anthropic adapters are tested with `respx`.
Current result: **84 passed**, ruff clean. V2 court-form, mail, response and
analytics services and the V3 billing, court-form ops, LLM router, presigned
URL and materialized-view paths are covered end to end.

Coverage gaps are primarily AWS Textract/S3 adapters that require AWS services,
Celery worker execution paths, PostgreSQL materialized views and HNSW indexing
(SQLite has neither), and some defensive branches. Run the suite against real
PostgreSQL, S3, Redis, Stripe test keys and Lob test keys in staging before
launch.

## Project layout

```
app/
  api/v1/         V1 auth, cases, documents, letters, webhooks
  api/v2/         Court forms, mail, responses, analytics, V2 tasks
  api/v3/         SetupIntents/billing, presigned URLs, court-form ops, views
  integrations/   OpenAI, Anthropic, S3, Textract, SendGrid, DocuSign, Stripe, Lob
  models/         SQLAlchemy 2.x models and domain enums
  schemas/        Pydantic request/response contracts
  services/       auth, cases, documents, OCR, RAG, PDF, court forms, mail,
                  response analysis, analytics, audit, storage, billing,
                  court-form ops, LLM router
  tasks/          Celery app/tasks, local background execution, dispatch
  utils/          security, validation, logging, errors
migrations/       Alembic environment + V1-V5 PostgreSQL schema
scripts/          DB init, seeding, S3 hardening, secrets loading
frontend/         Next.js app (auth, cases, payments, analytics, admin)
tests/            API, service, provider, cleanup and webhook tests
```

## Production notes and known limitations

Implemented safeguards:

- bcrypt password hashing, 30-minute access tokens, 7-day rotating refresh
  tokens, logout invalidation via per-user token versions (Redis adds a
  best-effort JTI denylist).
- Owner-scoped queries for cases and documents; admins can read across users;
  404 (not 403) prevents case enumeration.
- Upload MIME + magic-byte validation and a streamed size cap.
- Private file storage; S3 uploads request SSE-AES256.
- PII redaction before transcription is stored or sent to the LLM.
- Low-temperature prompts, source-only citation instructions, citation checks,
  and mandatory disclaimers.
- Webhook shared-secret verification and strict CORS origins.

Before production adoption, address:

1. **Provider credentials**: configure S3, Textract (or Tesseract), a real LLM
   provider, SendGrid, DocuSign, Sentry, and a managed Postgres/Redis.
2. **Legal review**: have counsel validate the seeded corpus, prompts, citation
   verification rules, disclaimer text, and retention policy. The seed corpus
   is educational, not authoritative.
3. **Encryption at rest**: enable disk/volume encryption for PostgreSQL and
   uploads; consider application-level encryption for `extracted_text` and
   register document keys with a KMS. Raw uploads contain PII by definition.
4. **Malware scanning**: magic-byte checks are not antivirus. Add ClamAV or a
   scanning service before documents are processed.
5. **Webhook authenticity**: the shared secret is a stopgap. Configure DocuSign
   Connect HMAC/mTLS and SendGrid's signed event webhook, and reject unsigned
   requests in production.
6. **Abuse controls**: rate limiting is implemented with Redis (in-process
   fallback when Redis is off). Add request size limits at the proxy and
   per-user generation quotas.
7. **Queue reliability**: Redis has no native dead-letter queue. Failed tasks
   are recorded on the document and in the audit log, but monitor Celery, set
   alerting, and consider RabbitMQ/SQS if a true DLQ is required.
8. **Operations**: run migrations with a dedicated job, back up Postgres, enable
   S3 versioning, ship audit logs to immutable storage, use TLS behind a reverse
   proxy, and restrict database roles.
9. **OCR/LLM compliance**: document data leaves your infrastructure when S3,
   Textract, OpenAI, or Anthropic are enabled. Review each provider's data
   processing terms and obtain user consent as required.
10. **Test artifacts**: tests use SQLite and stubbed providers; run an
    integration pass against PostgreSQL/pgvector, S3, Redis, and the real
    providers in a staging environment before launch.
11. **Court-form legal review**: the seeded forms are demo templates, not
    official court documents. Legal/ops must approve every real template,
    mapping and disclaimer placement, and verify the current version with the
    court. This backend does not e-file or represent the user.
12. **Payment collection UI**: the `/payments` page collects cards with
    Stripe Elements when `NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY` is set. The
    backend never hosts a card form.
13. **Live mail storage**: Lob needs a publicly reachable HTTPS PDF. V3 issues
    one-hour presigned URLs from a private bucket; production rejects local
    storage when `MAIL_PROVIDER=lob`. Run `scripts/configure_s3.py` in every
    environment.
14. **Analytics scale**: PostgreSQL reads use `mv_denial_patterns` and
    `mv_company_leaderboard`, refreshed hourly with `CONCURRENTLY`. SQLite
    (tests/local) falls back to application aggregation. Monitor refresh time
    and PostgreSQL memory as the case table grows.

## Notable implementation choices vs. the original plan

- Redis is optional locally: `TASK_MODE=local` uses Starlette background tasks
  while Celery remains the production path.
- `s3_url`/`s3_key` columns hold `local://` keys when local storage is selected.
- IP addresses use `VARCHAR(45)` instead of `INET` to keep the SQLite test path
  portable; PostgreSQL can be migrated to `INET` later.
- Python 3.12 in Docker; `psycopg` 3 (async) rather than `asyncpg`.
- `PyJWT` and direct `bcrypt` replace `python-jose`/`passlib`, which are no
  longer maintained for the tested Python versions.
- SQLAlchemy `Uuid` and JSONB-with-JSON-variant keep PostgreSQL production types
  while allowing the same models to run under SQLite tests.
