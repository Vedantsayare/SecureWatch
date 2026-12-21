# API

Base path: `/api/v1`. In development the full OpenAPI description is at `/api/v1/openapi.json`; production does not publish it.

## Sending events

Create a sensor in the app (**Sensors**, admins only) and keep its key; it is shown once.

```sh
curl https://watch.example.com/api/v1/ingest/events \
  -H "X-API-Key: $SECUREWATCH_API_KEY" -H "Content-Type: application/json" \
  -d '{"events": [{
        "occurred_at": "2026-12-22T09:30:00Z",
        "source_ip": "203.0.113.9",
        "event_type": "login_failed",
        "description": "Failed sign-in for kim",
        "username": "kim",
        "endpoint": "/login", "http_method": "POST", "status_code": 401
      }]}'
```

The answer is `202` with `accepted`, `first_id` and `last_id`.

- A batch holds 1 to 500 events. One invalid event rejects the whole batch, and the answer names the field.
- `occurred_at`, `source_ip`, `event_type` and `description` are required. `severity`, `user_agent` and `raw` (a JSON object up to 8 KB) are optional too.
- Times need a time zone. They may be up to 60 seconds in the future and 30 days in the past.
- Each API worker accepts 1,200 requests per minute from one sensor.

Event types: `login_failed`, `login_success`, `unauthorized_access`, `forbidden_access`, `not_found_enum`, `sql_injection_attempt`, `xss_attempt`, `path_traversal_attempt`, `rate_limit_exceeded`, `privilege_change`, `suspicious_file_access`, `mfa_failed`, `password_reset_request`, `port_scan`.

## Sessions

`POST /auth/login` sets three cookies. The access cookie lasts 15 minutes and the refresh cookie 7 days; scripts cannot read either. Every request that changes something needs the value of the third cookie, `sw_csrf`, in the header `X-CSRF-Token`.

With two-factor sign-in, login answers `mfa_required` and `POST /auth/mfa` completes it with the code.

## Endpoints

"Any" means admin or analyst. The role is checked by the server on every request.

| Path | Methods | Role |
|---|---|---|
| `/auth/login`, `/auth/mfa`, `/auth/refresh` | POST | public |
| `/auth/logout`, `/auth/password` | POST | any |
| `/auth/me` | GET | any |
| `/mfa/setup`, `/mfa/verify`, `/mfa/disable` | POST | any, own account |
| `/sessions`, `/sessions/{id}` | GET, DELETE | any, own sessions |
| `/ingest/events` | POST | sensor key |
| `/stream` | GET (server-sent events) | any |
| `/dashboard/summary`, `/timeline`, `/top-sources`, `/attention`, `/activity` | GET | any |
| `/events`, `/events/export.csv` | GET | any |
| `/events/{id}` | GET, PATCH | any |
| `/events/{id}` | DELETE | admin |
| `/alerts`, `/alerts/{id}` | GET | any |
| `/alerts/{id}/status`, `/alerts/{id}/assign` | PATCH | any |
| `/alerts/{id}/notes` | POST | any |
| `/incidents`, `/incidents/{id}`, `/incidents/{id}/report.md` | GET | any |
| `/incidents/{id}` | PATCH | any |
| `/ips`, `/ips/{ip}` | GET, PATCH | any |
| `/watchlist`, `/watchlist/{ip}` | GET, POST, DELETE | any |
| `/blocklist.txt` | GET | blocklist token |
| `/people` | GET (names for assigning) | any |
| `/rules` | GET | any |
| `/rules/{id}`, `/rules/{id}/backtest` | PATCH, POST | admin |
| `/notifications/channels`, `/rules`, `/deliveries` | GET, POST, PATCH, DELETE | admin |
| `/sensors` | GET, POST, DELETE | admin |
| `/users`, `/users/{id}/unlock` | GET, POST, PATCH, DELETE | admin |
| `/audit`, `/audit/export.csv` | GET | admin |
| `/settings` | GET, PATCH | admin |
| `/views` | GET, POST, PATCH, DELETE | any, own views |
| `/healthz`, `/readyz` (without `/api/v1`) | GET | public |

Lists answer `{"items": [], "total": 0, "page": 1, "page_size": 50}`, with at most 100 per page. `GET /events` accepts `q`, `severity`, `event_type` (both repeatable), `source_ip` (address or network), `username`, `from`, `to`, `triage_status`, `sort`, `order`, `page` and `page_size`.

## Live stream

`GET /stream` sends `event.batch`, `alert.created`, `alert.updated`, `incident.updated` and `stats`. To continue after an interruption, send the last ID in `Last-Event-ID`. `reset` means that too much was missed: load the data again. `signed_out` means the session has ended. One account may hold five connections per API worker.

## Errors

```json
{"error": {"code": "not_found", "message": "Alert not found.", "request_id": "…"}}
```

Quote the `request_id` when you search the server log; it is also in the `X-Request-ID` header. A `422` lists the invalid fields under `fields`.

## Blocklist for firewalls

```sh
curl https://watch.example.com/api/v1/blocklist.txt -H "Authorization: Bearer $BLOCKLIST_TOKEN"
```

One address per line. For devices that cannot send a header, `?token=` works as well, but the token may then appear in proxy logs.

## Checking webhook signatures

`X-SecureWatch-Signature` is `sha256=` followed by the HMAC-SHA256 of the raw body, keyed with the secret of the channel:

```python
expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
if not hmac.compare_digest(expected, request.headers["X-SecureWatch-Signature"]):
    raise PermissionError
```
