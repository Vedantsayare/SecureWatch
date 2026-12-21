# Architecture

## Parts

```mermaid
flowchart TB
  sensor[Sensors] -->|"POST /ingest/events<br/>X-API-Key"| caddy
  browser[Browser] <-->|"HTTPS, cookies, SSE"| caddy[Caddy]
  caddy <-->|"/api"| api["API: FastAPI on Gunicorn,<br/>2 workers by default"]
  caddy -.->|static files| browser
  api <-->|restricted role| db[(PostgreSQL 16)]
  detector["Detector:<br/>exactly 1 process"] <-->|restricted role| db
  migrate["Migrate: runs once,<br/>owner role"] --> db
  detector --> out[Mail server, webhooks]
```

| Part | Job |
|---|---|
| **Caddy** | Certificates, the built web pages with their security headers, and passing on `/api` without buffering |
| **API** | Sign-in, all data for the interface, event intake, live streams. Any number of workers |
| **Detector** | Reads new events in order, applies the rules, writes alerts, scores and incidents, sends notifications. One process, because it keeps recent events in memory |
| **Migrate** | Creates the restricted database role, runs migrations, sets permissions and adds the rule catalogue |
| **PostgreSQL** | All data, and all messages between the parts |

Business logic is in `backend/app/services` and `backend/app/detector`. The route files in `backend/app/api/v1` only connect it to HTTP.

## From event to alert

1. A sensor sends a batch. The API checks the key and every field, stores the batch in one transaction and issues `NOTIFY events`.
2. The detector wakes up and reads everything after its **cursor**, the ID of the last event it handled. Rules look at **sliding windows** in memory.
3. In one transaction it writes alerts, evidence, scores, incidents and the new cursor, plus one row per change in `stream_messages`. `NOTIFY` is part of that transaction, so nobody hears about an alert that was rolled back.
4. Each API worker hears the notification, reads the new rows once and passes them to its browsers.
5. Notifications leave after the commit, outside the transaction. A slow mail server delays nothing.

Every 30 seconds the detector also closes stale incidents, lets scores fade, checks hourly volumes and writes a heartbeat. The Overview shows a warning when that heartbeat is missing.

### What happens when something breaks

| Failure | Effect |
|---|---|
| Detector restarts | It rebuilds its windows from the database and continues at its cursor. Events wait; none is skipped or handled twice |
| A detection step fails | The transaction is rolled back, the windows are rebuilt, and the step runs again after a second |
| `NOTIFY` is lost | The detector also looks every second |
| Browser loses its connection | It reconnects with `Last-Event-ID` and gets up to 500 missed messages; after a longer gap it reloads its data |
| SecureWatch is unreachable for a sensor | The sensor keeps 5,000 events and drops the oldest beyond that. The application is never slowed down |
| Detector crashes while a message is being sent | That message can be lost. The alert is not: it is stored first |

### One alert per problem

Each finding has a `dedup_key`: rule, address and sometimes user. A partial unique index allows one open alert per key, so further matches add evidence, move "last seen" and may raise the severity. After an alert is closed, new activity opens a new one.

### Incidents and risk

Alerts about the same address or user within 6 hours belong together. Two or more alerts form an incident; a single alert stays an alert. The incident carries the furthest stage reached and the highest severity. An incident closes itself 24 hours after its last activity, once all its alerts are handled.

The risk score of an address adds the weights of its open alerts (Critical 40, High 25, Medium 10, Low 3). Each weight halves every 24 hours. Events in the last hour add up to 5 points, and the score stops at 100.

## Database

Two roles exist. The **owner** runs migrations. The API and detector use a **restricted role** that can only add to and read `audit_logs`; a trigger refuses changes even by the owner.

IDs in `events` and `stream_messages` become visible in order, because writers take a short transaction lock. Readers can therefore remember a single number and still miss nothing.

Events are deleted after the retention period set in Settings (90 days at first). Alerts, incidents and the audit log stay.

## Measurements

Measured on 2026-12-22 with the production stack (`docker-compose.prod.yml`). All of its containers were limited to **the same 2 CPU cores** to imitate a small server; the test program ran on other cores of the same machine. The database held 504,784 events.

| Target | Result |
|---|---|
| Sustain 200 events per second | **200 per second** for 45 s, 9,000 events, no failed request |
| Event to alert under 2 s (95th percentile) | **325 ms**; median 205 ms, slowest 470 ms, 82 of 82 attacks detected |
| Dashboard queries under 300 ms with 500,000 events | **slowest query 148 ms** (95th percentile), see below |

| Query | Median | 95th percentile |
|---|---|---|
| Overview figures | 66 ms | 91 ms |
| Events over time, 24 h | 24 ms | 36 ms |
| Events over time, 7 days | 54 ms | 69 ms |
| Top sources | 17 ms | 24 ms |
| Needs attention | 15 ms | 29 ms |
| Recent activity | 21 ms | 29 ms |
| Events, first page | 101 ms | 148 ms |
| Events, two filters | 100 ms | 120 ms |
| Events, text search | 63 ms | 76 ms |
| Alerts | 19 ms | 30 ms |

Latency runs from just before the request with the fifth failed login until the alert arrives on the live stream; drawing it in the browser is not included. In a browser, measured end to end through an application with the Python sensor, the alert was visible 1.2 s after the fifth failed login.

Limits of this test: 45 seconds shows a steady state, not a day of operation, and real server disks and shared CPUs may be slower.

## Known limits

- **One detector.** It is quick to restart but not redundant. Splitting events by address over several detectors would be the next step.
- **Rate limits count per API worker**, so with two workers up to twice the stated number can pass. Account lockout is exact, because it is stored in the database.
