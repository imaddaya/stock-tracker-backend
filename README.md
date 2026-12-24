# Stock Tracker Backend

FastAPI backend for the [stock tracker frontend](https://github.com/imaddaya/stock-tracker-frontend), providing authentication, portfolio membership, Alpha Vantage market data/caching and scheduled email summaries.

## Explore the full application

The paired Next.js frontend provides the interactive portfolio workflow. These captures use synthetic account and market data.

![Stock Tracker screen tour](docs/screenshots/walkthrough.gif)

1. **Search and save:** search a company or ticker and add it to the account's portfolio.

![Search and add a stock](docs/screenshots/01-search.png)

2. **Track positions:** open My Stocks, enter a quantity and purchase price, then inspect the calculated totals. Membership, decimal buy/sell records and position inputs are stored by this API.

![Example portfolio](docs/screenshots/02-portfolio.png)

3. **Inspect history:** open Details for weekly and monthly charts, then use Profile to configure the market-data key and email reminder.

![Stock history charts](docs/screenshots/03-history.png)

[Frontend setup and complete walkthrough](https://github.com/imaddaya/stock-tracker-frontend#readme)

## Storage boundaries

PostgreSQL stores users, encrypted API keys, saved symbols, market caches and reminder records. Share quantities and weighted average purchase prices are derived from immutable decimal buy/sell records in PostgreSQL and synchronize with the account across browsers.

## Configure

Use Python 3.12 (matching CI and the pinned Docker runtime), PostgreSQL 15 and optionally Docker Compose. This release requires Python 3.12 or newer.

```bash
git clone https://github.com/imaddaya/stock-tracker-backend.git
cd stock-tracker-backend/backend
cp .env.example .env
```

PowerShell: `Copy-Item .env.example .env`. Edit `.env` locally:

| Variable | Purpose |
| --- | --- |
| `EMAIL_ADDRESS`, `EMAIL_PASSWORD` | Gmail sender/app password for SMTP over TLS on port 465. |
| `JWT_SECRET` | Long random signing key. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `API_KEY_ENCRYPTION_KEY` | After installing dependencies, generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep it stable for existing encrypted rows. |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose database credentials; replace placeholders. |
| `DATABASE_URL` | Host Python's PostgreSQL URL, normally localhost port 5432. |
| `DOCKER_DATABASE_URL` | Same database within Compose, hostname `postgres`. |
| `FRONTEND_URL` | Exact frontend origin, e.g. `http://127.0.0.1:3000`, for CORS and email links. |
| `ALPHA_VANTAGE_API_KEY` | Optional server key used to download a refreshed stock catalog. Each user supplies a separate key for market requests. |

URL-encode reserved characters in database passwords used in URLs. Keep `.env` and real credentials out of Git and chat.

Use `postgresql+psycopg2://` to select the installed driver explicitly. Legacy `postgresql://` URLs are normalized to it so existing configuration continues to work after SQLAlchemy's default-driver change. Explicit driver URLs and SQLite URLs are preserved. CI exercises the legacy PostgreSQL form against its test database.

## Docker setup

From `backend/`, with `.env` completed:

```bash
docker compose up --build
```

Compose waits for PostgreSQL, runs `init_db.py`, and starts the API plus a separate scheduler. Initialization creates tables, encrypts legacy plaintext keys, enforces per-user stock uniqueness and upserts the included listing CSV. Back up an existing database before applying migrations. The database uses a named volume; deleting it is not a startup repair.

The API is http://127.0.0.1:8000; Swagger is `/docs`, ReDoc `/redoc`.

## Local Python setup

Use PostgreSQL matching `DATABASE_URL`, or start the included database only:

```bash
docker compose up -d postgres
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Generate the encryption key above and finish .env before initialization.
python init_db.py
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

PowerShell activation: `.\.venv\Scripts\Activate.ps1`. In a second terminal, activate that environment, stay in `backend/`, and run `python scheduler.py`. It checks each minute and records one delivery per user/local date. Run one scheduler instance for this demo. Uvicorn alone does not send reminders.

Start the frontend with `NEXT_PUBLIC_BACKEND_URL=http://127.0.0.1:8000`; visit `http://127.0.0.1:3000` so the origin matches `FRONTEND_URL`. Registration requires successful SMTP delivery; failure returns 503 and rolls back account creation.

## Refresh listings

`backend/listing_status.csv` is included for initial seeding. Configure the server-level Alpha Vantage key and run:

```bash
python import_stocks.py
```

The command validates the provider response before replacing the CSV and upserts metadata without deleting portfolio-linked records. A provider/rate-limit error preserves the old file. Previously saved symbols omitted from a newer listing remain; this command does not reconcile historical delistings.

## Tests

From `backend/`:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -v
```

Default tests use isolated SQLite and fake credentials, with email/market calls mocked. They cover authentication, token-purpose separation, signature/expiry checks, password-change invalidation, ownership, scoped caches, duplicate portfolios, POST-confirmed deletion, encryption and catalog preservation.

For PostgreSQL, set `TEST_DATABASE_URL` to a dedicated disposable test database and run the same command. The fixture creates/drops its test tables; never point it at data you need. GitHub Actions supplies a separate PostgreSQL 15 service.

Dependencies are defined in `pyproject.toml` and pinned in `uv.lock`. Regenerate pip/Docker requirements after an intentional update:

```bash
uv lock
uv export --locked --no-dev --no-emit-project --no-hashes --format requirements-txt --output-file backend/requirements.txt
uv export --locked --group dev --no-emit-project --no-hashes --format requirements-txt --output-file backend/requirements-dev.txt
```

JWT encoding/verification uses PyJWT with an explicit algorithm and required expiry/purpose claims. Standard HS256 token shapes are retained. Password creation/reset/login is limited to 72 UTF-8 bytes to prevent bcrypt truncation and oversized-input errors. An old oversized password requires a reset.

## Limits

Alpha Vantage quotas and provider availability apply. GET requests do not verify email or delete an account; those actions require POST confirmation. This is a local portfolio application; public deployment requires its own HTTPS, credential management, abuse controls and operations review.


## Positions and transaction history

`GET /portfolio/positions` returns the authenticated account's remaining quantities and weighted average purchase price. `GET /portfolio/transactions/{symbol}` returns that account's newest-first trade history. `POST /portfolio/transactions/{symbol}` accepts `side` (`buy` or `sell`), positive decimal `quantity`/`price` (up to six decimal places), and a UUID `request_id`.

Record an opening Buy to establish a position, then further buys/sells. The same request ID replays the original trade; reusing it for different values returns 409. PostgreSQL serializes changes per account so concurrent sells cannot oversell. Stock removal refuses a positive position and retains trade history after a zero position is removed. Account deletion still removes all account data.

Run `python init_db.py` to create the additive transaction table in an existing configured PostgreSQL database. Back up valued data first. The change adds a table and does not infer trades from browser-only holdings. Review old browser inputs and record opening buys in the frontend; previous local inputs remain in that browser.

Verification on 23 December 2026: **29 PostgreSQL tests passed**, covering existing market/account behavior plus trade replay, owner isolation, validation, average cost and concurrent oversell prevention. The frontend's actual browser check passed Buy/Sell, reload/history and a second browser context using cached synthetic quotes and no live email/market calls. See the [frontend evidence](https://github.com/imaddaya/stock-tracker-frontend#account-backed-positions). Default SQLite tests skip the PostgreSQL-specific row-lock check. Trade history currently has no pagination; this is a small portfolio demonstration, not a high-volume trading system.

Mutation clients must send `X-Portfolio-Owner-Id` with the owner ID from `GET /user/profile` when adding a symbol, recording a trade or removing a saved symbol. A changed authenticated account returns 409; a missing precondition returns 422. The UI freezes its displayed session and refuses mutations after another tab changes the token.

Fresh release checks, container versions and operating limits are recorded in [verification](docs/VERIFICATION-UPGRADES.md).
