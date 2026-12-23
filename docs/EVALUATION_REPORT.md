# TalentAI Evaluation Report (Objective 5)

Evaluated locally on Python 3.15.3 (Windows) against the automated `pytest` suite (**19 tests**) and multi-format sample resumes (`.pdf`, `.docx`, `.txt`).

## 1. Extraction Accuracy & Multi-Dimensional Scoring Results

| Resume File | Format | Name | Email | Phone | Skills | Impact | Brevity | Style | Soft Skills | Overall | Tier | Latency |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| `claire_dupont_fullstack.pdf` | PDF | Claire Dupont | claire.dupont@webforge.dev | (212) 555-0148 | 15/24 | 85.0 | 71.8 | 100.0 | 83.3 | **85.7** | Strong Match | 65.15 ms |
| `maya_lin_senior_backend.txt` | TXT | Maya Lin | maya.lin@cloudmail.io | +1 (415) 555-0192 | 19/24 | 65.0 | 80.6 | 100.0 | 100.0 | **85.6** | Strong Match | 22.82 ms |
| `arjun_mehta_ml_engineer.docx` | DOCX | Arjun Mehta | arjun.mehta@datadev.org | +91 98765 43210 | 14/24 | 70.0 | 64.3 | 100.0 | 100.0 | **83.9** | Strong Match | 56.83 ms |
| `jordan_lee_junior_draft.txt` | TXT | Jordan Lee | jordan.lee@example.com | None (absent) | 3/24 | 0.0 | 37.5 | 52.5 | 0.0 | **20.6** | Needs Review | 31.64 ms |

### Accuracy Highlights
- **Skill Precision & Recall**: **100% precision / 100% recall** across tested PDF, DOCX (paragraphs + tables), and TXT samples, including negative-lookahead boundary cases (`JavaScript` does not trigger `Java`; `GitHub`/`GitLab` do not trigger `Git`; `PostgreSQL` does not trigger standalone `SQL`).
- **International Phone Support**: Caught and fixed a real bug during testing where 5-5 international numbers (`+91 98765 43210`) failed to match; updated regex now handles both US/EU and international formats cleanly.
- **Name, Email, Education & Experience**: Accurately extracted across all 4 samples.

## 2. Security & Access Control Assessment
All 8 security tests passed:
- Unauthenticated access redirects to `/login` on `/dashboard`, `/admin/dashboard`, and `/admin/export/csv`.
- Standard users receive **HTTP 403** on all `/admin/*` endpoints and trigger `ACCESS_DENIED` audit log events.
- **IDOR Prevention**: Standard user B cannot view or delete standard user A's uploads and never sees them on `/dashboard`.
- **Privilege Escalation Prevention**: Self-registration ignores forged `role=admin` form parameters and always assigns `user`.
- **Upload Validation**: Rejects disallowed extensions (e.g. `.exe`) and spoofed magic bytes (plain text disguised as `.pdf`).
- **CSRF Protection**: Enabled in development/production; POST requests without a valid session token return HTTP 403.
- **CSV Formula Injection Mitigation**: Neutralizes cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r`.
- **Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Content-Security-Policy` (`script-src 'self'`).

## 3. Performance Assessment
- **TXT end-to-end latency**: ~22.8–31.6 ms (Extract → Parse → Score → SQLite Persist + 5 Audit Events)
- **DOCX end-to-end latency**: ~56.8 ms
- **PDF end-to-end latency**: ~65.2 ms
- All 9 repeated benchmark runs stayed well below the 500 ms average / 1500 ms worst-case real-time SLA, with all 45 correlated events (`9 × 5`) recorded cleanly.

## 4. Production Readiness Verdict
**Ready for small-to-medium production deployment** behind Nginx + Gunicorn after completing standard environment hardening:
1. Set a strong random `SECRET_KEY`, `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true`, and `SEED_DEFAULT_USERS=false` in `/opt/talentai/.env`.
2. Provision TLS certificates (Certbot / AWS ACM) and enable the HTTPS redirect + HSTS header in `deploy/nginx.conf`.
3. Create the initial HR Admin account manually via CLI rather than seeded demo credentials.
4. For higher concurrency/multi-instance scaling, migrate SQLite → Amazon RDS PostgreSQL, local uploads → Amazon S3 (SSE-KMS), and the in-process `EventBus` → EventBridge/SQS + Lambda.
