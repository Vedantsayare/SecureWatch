# Security testing

All tests ran on 2026-12-22 against the production stack (`docker-compose.prod.yml`) on a local machine, with random secrets.

| Test | Result |
|---|---|
| OWASP ZAP baseline | From 2 medium and 6 low findings to **none**; notes for information remain |
| Manual checklist, scripted | **45 of 45** as expected |
| Browser tests under the final content policy | 44 of 44 passed, no violation reported |
| Role matrix: every route, every role, signed out | passed, part of the backend tests |
| `pip-audit`, `npm audit --omit=dev` | no known vulnerabilities |
| gitleaks over the whole git history | no findings |

What these tests do not cover: the ZAP baseline is a passive scan and saw the public pages only, not the signed-in area. No independent person has tested SecureWatch. Plan a penetration test before you rely on it for something important.

## ZAP before and after

Reports: [before](zap/before.md), [after](zap/after.md).

| Finding before | Risk | Fix |
|---|---|---|
| No content security policy | Medium | `default-src 'none'`, then only our own scripts, styles, fonts and images; nothing inline, no frames |
| No protection against framing | Medium | `frame-ancestors 'none'` and `X-Frame-Options: DENY` |
| No `Strict-Transport-Security` | Low | One year, including subdomains |
| No `X-Content-Type-Options` | Low | `nosniff` |
| No permissions policy | Low | Camera, microphone, location, payment and USB switched off |
| No opener, embedder and resource policies (3 findings) | Low | `same-origin`, `require-corp`, `same-origin` |

Three more changes came out of the same review:

- `Server` and `Via` no longer name the software.
- A missing file under `/assets` answers 404. Before, it returned the start page with status 200.
- `robots.txt` exists and keeps search engines out. Before, that address returned the start page too.

Still listed for information: ZAP recognises a modern web application, notes that pages are not stored (intended), and that files with a hash in their name may be (intended).

The strict policy needed one change in the app. The Radix dialog library adds a style element to stop the page from scrolling; a small replacement does the same without one.

## Manual checklist

These attacks were scripted and run against the production stack.

| Area | Attempt | Answer |
|---|---|---|
| Role tampering | Analyst opens users, audit log, sensors, settings, channels | 403 |
| | Analyst makes themselves admin, or switches off a rule | 403 |
| | Token with changed content, or with `alg: none` | 401 |
| Others' objects (IDOR) | Analyst ends an admin's session | 404 |
| | Analyst changes or deletes an admin's saved view | 404, and it is not listed |
| Mass assignment | Extra field in a status change; new source address for an event; role in the sign-in form | 422 |
| CSRF | Missing token, invented token, valid token of another session | 403 |
| | Foreign origin | no CORS permission |
| Sessions | Copied access and refresh cookies used after sign-out | 401 |
| | Cookie attributes | `HttpOnly`, `Secure`, `SameSite=Strict` |
| Input | SQL in the search box | treated as text |
| | SQL in the sort order; page size of 100,000 | 422 |
| | Broken identifier | 422 without internal details |
| | 9 MB body | 413 |
| Machine access | Events without or with a wrong key; stream without session; wrong blocklist token | refused |
| | API description in production | 404 |
| Accounts | Wrong password and unknown name | same message |
| | Unknown name, several failures | locks like a real one |
| Delivery | Security headers on the start page | present |

### A few by hand

```sh
base=https://watch.example.com/api/v1

# Signed out: 401
curl -i $base/alerts

# Change without a CSRF token: 403
curl -i -b cookies.txt -X POST $base/views -H "Content-Type: application/json" \
  -d '{"page": "events", "name": "x", "query": {}}'

# Same cookies after signing out in the browser: 401
curl -i -b cookies.txt $base/auth/me
```

In Burp or Postman, repeat any request of an analyst with the ID of an object that belongs to somebody else, and any admin request with an analyst's cookies. The answers should be 404 and 403.

## Script in event text

Events with `<script>` and `onerror` payloads and SQL fragments were sent through the intake API and checked in the browser: they appear as plain text, because the interface never inserts raw HTML. The CSV export is tested against formulas that begin with `=`, `+`, `-` or `@`.

## In every build

CI runs the secret scan, vulnerability checks for Python and Node, linters and type checks, and builds the production images.
