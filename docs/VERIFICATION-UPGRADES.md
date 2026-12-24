# Stock portfolio release verification


## Release verification — 24 December 2026

- Python **3.12.16**: **30 PostgreSQL 15.19 tests passed**; the default SQLite run passed 29 and deliberately skipped the PostgreSQL row-lock test. Covered owner isolation, decimal buys/sells, weighted average costs, replayed request IDs, concurrent oversell prevention, authentication and controlled email/provider behavior.
- Production Next.js 15.5.31: **eight Chromium regressions passed**, including explicit account confirmation/deletion, old-tab add/trade/remove rejection, correct owner headers for normal adds, and protection of a newer login from a late old-session 401. ESLint and TypeScript checks passed.
- A separate real UI/API/PostgreSQL flow bought five shares, sold one, reloaded two immutable records and confirmed four shares in an independent browser context. Desktop and 390px mobile captures were reviewed; no whole-page mobile overflow was observed.
- Built both committed Dockerfiles with pinned **Python 3.12.16 / Node 24.23.0** bases. A fresh login to the rebuilt container pair retained the four-share position and two-record history after reload, including mobile layout. Repeated database initialization preserved all trade records. No real owner database was used.
- Removed unsupported older Python dependency branches, updated dnspython to **2.9.2** and OpenTelemetry API to **1.46.2**, and updated the container's pip tool to **26.3.1**. Audits of the actual Windows environment, actual Linux image inventory and npm dependencies reported **zero known vulnerabilities**. All 38 active Windows lock entries match their installed versions; pip check passed in both runtimes.
- Docker and CI now agree on Python/Node major versions. Frontend Docker builds use `npm ci` and the explicit public API build argument. Compose binds local ports to loopback; Docker contexts exclude private environment files. Backend image inspection confirmed `.env` is absent.

The release uses synthetic accounts, cached quotes and explicit network guards: live Alpha Vantage, SMTP/scheduled delivery and production HTTPS were not exercised. Existing provider/email tests use controlled transports. Tokens remain in browser storage; production hardening is outside this local demo. Old browser-only holdings require reviewed opening trades; transaction history is unpaginated, and displayed profit/loss excludes realized tax gains. Two upstream dependency deprecation warnings remain non-failing.
