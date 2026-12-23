# TalentAI Architecture & Cloud Mapping

This document covers **Objectives 1 & 2**: identifying every component in the TalentAI pipeline, explaining the event-driven resume processing flow, and mapping each component to production AWS architecture with security and cost considerations.

## 1. Core System Components

| Component | File / Module | Role |
|---|---|---|
| **Web & API Layer** | [app.py](../app.py), [routes/](../routes/) | Flask app factory handling authentication, uploads, dashboards, candidate detail, comparison, CSV export, CSRF protection, and security headers. |
| **Multi-Format Extractor** | [services/extractor.py](../services/extractor.py) | Validates file signatures (magic bytes) and extracts normalized text from PDF (`PyPDF2`), DOCX (`python-docx`, paragraphs + tables), and plain text (UTF-8/Latin-1 fallback). |
| **Regex NLP Engine** | [services/parser.py](../services/parser.py) | Extracts candidate name, email, phone number, education, experience years, and technical skills against a controlled **24-skill vocabulary** with boundary-aware regex patterns. |
| **4-Dimension Scoring Model** | [services/scorer.py](../services/scorer.py) | Evaluates **Impact (30%)**, **Brevity (20%)**, **Style (25%)**, and **Soft Skills (25%)**, yielding an overall score (0–100), tier classification, and actionable recommendations. |
| **Event-Driven Pipeline** | [services/pipeline.py](../services/pipeline.py) | Lightweight `EventBus` emitting correlated events (`RESUME_UPLOADED` → `TEXT_EXTRACTED` → `PROFILE_PARSED` → `TALENT_SCORED` → `RECORD_PERSISTED` / `PIPELINE_FAILED`). |
| **Persistence & Audit Store** | [models/database.py](../models/database.py) | Parameterized SQLite layer (WAL mode, FK constraints) for `users`, `candidates`, and immutable `activity_logs`. |
| **RBAC & Auth** | [auth/decorators.py](../auth/decorators.py) | Enforces authenticated sessions, HR admin role restriction (`@admin_required`), and strict record-level ownership (`owner_id == session["user_id"] or role == "admin"`). |
| **Deployment Stack** | [deploy/](../deploy/) | Production Gunicorn WSGI config, Nginx reverse proxy config (upload limits, static caching, security headers), and systemd unit. |

## 2. Event-Driven Resume Processing Flow

```mermaid
flowchart LR
    U["User / HR Admin Browser"] -->|POST /upload + CSRF| N["Nginx Reverse Proxy"]
    N -->|WSGI| F["Flask Upload Gate"]
    F -->|Validate ext, size, magic bytes| EB(("EventBus"))
    EB -->|RESUME_UPLOADED| E["Extractor (PyPDF2 / python-docx / TXT)"]
    E -->|TEXT_EXTRACTED| P["Regex NLP Parser (24 Skills)"]
    P -->|PROFILE_PARSED| S["4D Scoring Model"]
    S -->|TALENT_SCORED| DB[("SQLite / RDS")]
    DB -->|RECORD_PERSISTED| LOG[("Activity Logs")]
    EB -.->|PIPELINE_FAILED| LOG
    DB -->|Role-Filtered View| DASH["Standard User / HR Admin Dashboard"]
    DASH -->|Admin Only + Formula-Safe| CSV["CSV Export"]
```

Every resume upload is assigned a unique `correlation_id` (12-char hex) so HR admins can trace the exact latency and outcome of every stage (`Ingest → Extract → Parse → Score → Persist`) in the Audit Logs view and on each candidate's detail report.

## 3. Controlled 24-Skill Technical Vocabulary

1. Python · 2. Java · 3. JavaScript · 4. TypeScript · 5. C++ · 6. SQL · 7. Flask · 8. Django · 9. React · 10. Node.js · 11. HTML · 12. CSS · 13. AWS · 14. Docker · 15. Kubernetes · 16. Git · 17. Linux · 18. REST API · 19. Machine Learning · 20. Data Analysis · 21. Pandas · 22. TensorFlow · 23. PostgreSQL · 24. CI/CD

Precision guards prevent false positives:
- `Java` uses a negative lookahead `(?!script)` so it does not match `JavaScript`.
- `Git` uses `(?!hub|lab)` so it does not match `GitHub` or `GitLab` URLs.
- `C++` uses non-word boundary lookarounds `(?<!\w)c\+\+(?!\w)`.

## 4. AWS Cloud Architecture Mapping

```mermaid
flowchart TD
    CF["Route 53 / CloudFront (HTTPS)"] --> ALB["Application Load Balancer"]
    ALB --> WEB["ECS Fargate / EC2 (Nginx + Gunicorn + Flask)"]
    WEB -->|Presigned / Private Upload| S3["Amazon S3 (SSE-KMS, Lifecycle to Glacier)"]
    S3 -->|S3 ObjectCreated Event| EBR["Amazon EventBridge"]
    EBR --> L1["Lambda: Text Extractor"]
    L1 --> SQS["SQS Queue + DLQ"]
    SQS --> L2["Lambda: NLP Parser & 4D Scorer"]
    L2 --> RDS["Amazon RDS PostgreSQL (Multi-AZ)"]
    L1 & L2 & WEB --> CW["CloudWatch Logs, Metrics & Alarms"]
    COG["Amazon Cognito + IAM Roles"] -.-> WEB
```

### Security Best Practices (AWS Alignment)
- **IAM Least Privilege**: Extractor Lambda gets `s3:GetObject` only; parser/scorer Lambda gets `rds-db:connect` scoped to app tables.
- **Encryption**: SSE-KMS on S3 resume bucket, TLS 1.3 in transit (ACM + Nginx/ALB), password hashing (`scrypt`/PBKDF2 via Werkzeug), `HttpOnly` + `SameSite=Lax` + `Secure` cookies.
- **Networking**: Private subnets for RDS and compute; public subnets strictly for ALB/NAT Gateway; security groups restrict port 5432 to app SG only.
- **Audit & Compliance**: Immutable `activity_logs` map to CloudWatch Logs with retention policies and alarms on `PIPELINE_FAILED` or spikes in `ACCESS_DENIED`.

### Cost Management Strategies
- **Serverless Compute**: Running extraction/parsing/scoring on AWS Lambda charges only for millisecond execution instead of idle 24/7 servers.
- **S3 Lifecycle Rules**: Transition processed raw resumes from S3 Standard → S3 Infrequent Access (30 days) → Glacier Instant Retrieval (90 days).
- **Right-Sized Storage & Scaling**: Use Aurora Serverless v2 or RDS `t4g.micro`/`t4g.small` during early growth and scale horizontally behind ALB as upload volume increases.
