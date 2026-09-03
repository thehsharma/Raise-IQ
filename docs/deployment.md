# Deploying RaiseIQ

The application is a modular monolith: one FastAPI process and one Next.js
process. There is no Kubernetes, no message queue and no service mesh, because a
plant handling tens of enquiries a day does not have a problem those solve.

## Before anything else

Production will **refuse to start** unless these are set. That is deliberate —
failing loudly at boot is far better than running insecurely and never noticing.

```bash
RAISEIQ_ENVIRONMENT=production
RAISEIQ_SECRET_KEY=<at least 32 random characters>
RAISEIQ_CORS_ORIGINS=https://raiseiq.yourcompany.com
```

Generate a key with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The startup check rejects the development default key, any key under 32
characters, and a CORS wildcard.

## 1. Database: SQLite → PostgreSQL

SQLite is a development convenience. It has one writer at a time, which is fine
for one developer and wrong for an office.

```bash
RAISEIQ_DATABASE_URL=postgresql+psycopg://raiseiq:<password>@db-host:5432/raiseiq
```

Nothing else changes — SQLAlchemy handles the dialect, and the migrations were
written with `render_as_batch` so they run on both.

```bash
pip install "psycopg[binary]"
alembic upgrade head
```

Do **not** run the demo seed in production. It creates accounts with a published
password. Create the first administrator manually instead:

```bash
python - <<'PY'
from app.db.session import SessionLocal
from app.core.security import hash_password
from app.models import User, UserRole
with SessionLocal() as db:
    db.add(User(email="you@company.com", full_name="Your Name",
                hashed_password=hash_password("<a strong password>"),
                role=UserRole.ADMIN))
    db.commit()
PY
```

## 2. File storage

Uploads go to `RAISEIQ_UPLOAD_DIR`, which must be a persistent volume — not the
container filesystem, which disappears on redeploy.

For more than one backend instance, move to object storage (S3 or Supabase
Storage). `app/services/files.py` is the only module that touches disk;
`store_upload` is the single function to change.

## 3. Backend process

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Behind a reverse proxy terminating TLS. Four workers is a reasonable start;
the deterministic engines are microseconds, so the bottleneck will be database
I/O and, in live mode, AI calls.

A minimal container:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## 4. Frontend

```bash
cd frontend
NEXT_PUBLIC_API_URL=https://api.yourcompany.com/api/v1 npm run build
npm run start
```

`NEXT_PUBLIC_*` values are **baked into the browser bundle at build time**, so
they must be set for the build, not just at runtime — and may only ever hold
non-secret values.

## 5. Turning on live AI

```bash
RAISEIQ_AI_MODE=live
RAISEIQ_AI_API_KEY=<key>
RAISEIQ_AI_MODEL=claude-opus-5
```

The key is read by the backend only. It never reaches the browser.

Roll it out on a few enquiries first and compare against mock mode. If the
provider is unavailable, extraction returns a readable message and the enquiry
falls back to manual entry rather than the request failing.

## 6. Before going live

- [ ] `RAISEIQ_DEBUG=false`
- [ ] API docs confirmed disabled (they are, automatically, in production)
- [ ] Database backups scheduled and a restore actually tested
- [ ] Upload directory on a persistent, backed-up volume
- [ ] TLS everywhere; HTTP redirects to HTTPS
- [ ] Rate limiting on `/auth/login` at the proxy — **not yet in the app**
- [ ] Real plant capabilities and rates entered; `is_demo_data` cleared
- [ ] Approval thresholds agreed with management
- [ ] `pytest` green against the production configuration
- [ ] A named person owns the administrator account

## Known gaps to close first

| Gap | Why it matters | Suggested fix |
|---|---|---|
| JWT in `localStorage` | Readable by any script that gets injected | httpOnly cookie + CSRF token |
| No login rate limiting | Password guessing is unthrottled | Limit at the proxy, then in-app |
| Secrets in `.env` | Fine for one server, awkward beyond that | Platform secrets manager |
| No background workers | A slow AI call holds a request open | Queue extraction, poll for status |

None of these block a shadow-mode pilot on an internal network. All of them
should be closed before the system is reachable from the internet.
