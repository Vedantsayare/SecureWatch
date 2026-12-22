<div align="center">

<img src="frontend/public/mark.svg" width="56" alt="">

# SecureWatch

**Real-time security monitoring for your applications and Windows machines.**

Events stream in, ten detection rules analyse them as they arrive, and alerts reach your screen in about a second.

![Python](https://img.shields.io/badge/Python-3.12-1F4E5F?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-1F4E5F?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-1F4E5F?style=flat-square&logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-strict-1F4E5F?style=flat-square&logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-1F4E5F?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-1F4E5F?style=flat-square&logo=docker&logoColor=white)

[Features](#features) · [Architecture](#architecture) · [Quick start](#quick-start) · [Sources](#connect-a-source) · [Configuration](#configuration) · [Deploy](#deploy-to-a-server) · [Security](#security)

<br>

<img src="docs/screenshots/overview-light-1440.png" alt="Overview: serious alerts without an owner, key figures, events over time" width="900">

</div>

## Features

| | |
|---|---|
| **Live stream** | Every event appears the moment it arrives; pause, filter by severity and type |
| **Detection** | 10 rules: brute force, credential stuffing, distributed brute force, login after failures, probing of protected pages, enumeration, injection attempts, privilege change after a new login address, admin access outside business hours, unusual volume, plus a watchlist |
| **Alerts** | One alert per problem with its evidence events, MITRE ATT&CK technique and timeline; assign, comment, close with a reason |
| **Incidents** | Related alerts grouped into one story with its attack stage (recon → access → compromise) and an exportable report |
| **Risk scores** | Every source address gets a score from its alerts that fades over time |
| **Tuning** | Change a rule threshold and **backtest** it against past events before saving |
| **Notifications** | In-app, browser, e-mail and signed webhooks (Slack, Teams, Discord), routed by severity |
| **Response** | Watchlist, and a blocklist feed your firewall can fetch |
| **Audit log** | Who did what, with values before and after; the application cannot change it |
| **Two roles** | Admins manage rules, sensors, users and settings; analysts investigate |

<table>
<tr>
<td width="50%"><img src="docs/screenshots/live-dark-1440.png" alt="Live stream in the dark theme"><p align="center"><sub>Live events, dark theme</sub></p></td>
<td width="50%"><img src="docs/screenshots/alert-detail-light-1440.png" alt="Alert with evidence and timeline"><p align="center"><sub>Alert with evidence and timeline</sub></p></td>
</tr>
<tr>
<td><img src="docs/screenshots/incident-detail-light-1440.png" alt="Incident with stages and narrative"><p align="center"><sub>Incident: stages and what happened</sub></p></td>
<td><img src="docs/screenshots/rule-backtest-dark-1440.png" alt="Backtest of a changed rule"><p align="center"><sub>Backtest a threshold before saving it</sub></p></td>
</tr>
</table>

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    W[Windows agent]
    P[Python / Node<br/>middleware]
    L[Log agent]
    S[SecureWatch<br/>itself]
  end
  W & P & L -- "HTTPS + sensor key" --> API
  S --> API
  B[Browser] <-- "REST + live stream (SSE)" --> API[API<br/>FastAPI]
  API <--> DB[(PostgreSQL)]
  DB -- "NOTIFY events" --> D[Detector<br/>rules · scores · incidents]
  D -- "alerts + NOTIFY" --> DB
  D --> N[E-mail · webhooks]
```

1. A sensor sends a batch of events; the **API** checks its key, stores the events and notifies the detector.
2. The **detector** keeps recent events in memory windows and applies every rule. Matches become alerts, scores and incidents in one transaction.
3. Each API worker hears the change and pushes it to open browsers over **Server-Sent Events**. A dropped connection resumes where it stopped.

PostgreSQL also carries the messages (`LISTEN/NOTIFY`), so there is no Redis or Kafka to run.

**Measured** on 2 CPU cores with 500,000 stored events: 200 events/s sustained, 95% of alerts within 325 ms, every dashboard query under 150 ms. Details in [docs/architecture.md](docs/architecture.md).

| Layer | Technology |
|---|---|
| API and detector | Python 3.12, FastAPI, SQLAlchemy 2 (async), Pydantic 2, Alembic |
| Database and messaging | PostgreSQL 16 with `LISTEN/NOTIFY` |
| Interface | React 18, TypeScript, Vite, TanStack Query and Table, Tailwind CSS, Recharts |
| Delivery | Docker Compose, Caddy (automatic HTTPS), GitHub Actions |

## Quick start

You need **Docker Desktop**, nothing else.

```bash
git clone https://github.com/<your-username>/securewatch.git
cd securewatch
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
```

Open `.env` and replace every `change-me`. Generate each secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use the same value for `POSTGRES_PASSWORD` and the password inside `DATABASE_URL`. The two `SEED_*_PASSWORD` values are your sign-in passwords: at least 10 characters with upper case, lower case, a digit and a symbol.

```bash
docker compose up -d --build
```

| Open | What |
|---|---|
| http://localhost:5173 | SecureWatch: sign in with `SEED_ADMIN_USERNAME` |
| http://localhost:8025 | Mailpit: catches the alert e-mails in development |

SecureWatch records its own sign-ins and refused requests, so the dashboard comes alive as soon as you use it. Try five wrong passwords and watch **Live**.

## Connect a source

Create a sensor under **Sensors** (admins only). Its key is shown once.

| Source | How |
|---|---|
| **Windows** (PC, server or VM) | [PowerShell agent](sensors/windows/README.md) for the Security log: logons, failed logons, lockouts, account and group changes |
| **Python** web app | [ASGI middleware](sensors/python/README.md): failed logins, 401/403/404, injection attempts |
| **Node** web app | [Express middleware](sensors/node) |
| **Nginx / Caddy** | [Log agent](sensors/logtail/securewatch_logtail.py) follows the JSON access log |
| **Anything else** | `POST /api/v1/ingest/events`, see [docs/api.md](docs/api.md) |

```bash
curl http://localhost:8000/api/v1/ingest/events \
  -H "X-API-Key: $SENSOR_KEY" -H "Content-Type: application/json" \
  -d '{"events":[{"occurred_at":"2026-12-22T09:30:00Z","source_ip":"203.0.113.9",
       "event_type":"login_failed","description":"Failed sign-in for kim","username":"kim"}]}'
```

## Configuration

Everything is set in `.env`, which git ignores. [`.env.example`](.env.example) lists every variable with a comment.

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development` or `production` (production refuses weak or placeholder secrets) |
| `APP_BASE_URL`, `CORS_ALLOWED_ORIGINS` | public address of the interface |
| `POSTGRES_*`, `DATABASE_URL` | database owner, used for migrations only |
| `APP_DB_USER`, `APP_DB_PASSWORD` | restricted database role of the API and detector |
| `JWT_SECRET`, `CSRF_SECRET`, `TOTP_ENCRYPTION_KEY` | sign sessions, CSRF tokens; encrypt two-factor secrets |
| `SEED_ADMIN_*`, `SEED_ANALYST_*` | the two accounts created at start |
| `REQUIRE_ADMIN_MFA` | admins must set up two-factor sign-in |
| `SMTP_*` | outgoing e-mail (Mailpit in development) |
| `BLOCKLIST_TOKEN` | token a firewall uses to fetch the blocklist |
| `SELF_MONITORING` | record SecureWatch's own activity as events |
| `SENSOR_BIND`, `SENSOR_PORT` | let virtual machines on your PC send events (development) |

## Deploy to a server

On a server with Docker, a domain name and ports 80/443 open:

```bash
cp .env.example .env && chmod 600 .env    # fill in, with APP_ENV=production and SITE_ADDRESS=your.domain
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml run --rm api python -m app.cli create-user --role admin
```

**Free alternative:** interface on Vercel, server on Render, database on Neon, no card needed: [docs/deploy-free.md](docs/deploy-free.md).

Caddy obtains the HTTPS certificate. The last command asks for the password without showing it. Pushing a tag such as `v1.0.1` can deploy automatically over SSH; see [.github/workflows/deploy.yml](.github/workflows/deploy.yml).

## Security

- **Passwords**: Argon2id hashes, password policy, lockout after 5 failures, optional TOTP two-factor sign-in.
- **Sessions**: `HttpOnly`, `Secure`, `SameSite=Strict` cookies, short-lived tokens, CSRF tokens, revocable sessions.
- **Browser**: strict Content Security Policy without inline code, HSTS, no framing; attacker text is always shown as text.
- **Server**: role checks on every route, strict input validation, rate limits, generic errors, non-root read-only containers.
- **Audit**: an append-only log the application's database role cannot alter.
- **Tested**: OWASP ZAP baseline from 8 findings to none, plus a 45-step attack checklist ([docs/security-testing.md](docs/security-testing.md), [threat model](docs/threat-model.md)).

## Project layout

```
backend/     API, detector, database models and migrations
frontend/    React interface
sensors/     Windows, Python, Node and log agents
docs/        architecture, API, threat model, security testing, screenshots
.github/     CI and deploy workflows
```

## Documentation

[Architecture](docs/architecture.md) · [API](docs/api.md) · [Threat model](docs/threat-model.md) · [Security testing](docs/security-testing.md) · [Windows agent](sensors/windows/README.md)
