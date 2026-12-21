# Threat model

SecureWatch stores what attackers do and decides what defenders see. Someone who can switch it off, blind it or read it gains a lot, so it is a target itself.

## What needs protecting

| Asset | Why |
|---|---|
| Events, alerts and incidents | Show weak spots, usernames and addresses; if changed, an attack stays hidden |
| Audit log | Proof of who did what, including insiders |
| Accounts and sessions | Give access to everything above |
| Sensor keys | Allow false events, or a flood that hides real ones |
| Detection rules and routing | Switching off a rule is the quietest attack |
| Secrets in the environment | Sign sessions and decrypt two-factor secrets |

## Who might attack

- **Outsiders** without an account, who reach the sign-in page and the intake API.
- **Attackers of a monitored application.** They write text that ends up in events: names, paths, browser strings. *All event content is hostile.*
- **An analyst** going beyond their role, or someone using a stolen session.
- **A stolen sensor key**, for example from a compromised application server.

## Trust boundaries

```mermaid
flowchart LR
  subgraph untrusted[Not trusted]
    B[Browsers]
    S[Sensors and<br/>event content]
    W[Webhook receivers]
  end
  subgraph edge[Edge]
    C[Caddy]
  end
  subgraph inside[Internal network]
    A[API]
    D[Detector]
    P[(PostgreSQL)]
  end
  B -- 1 --> C
  S -- 2 --> C
  C --> A
  A -- 3 --> P
  D -- 3 --> P
  D -- 4 --> W
```

1. Browser to server: TLS, session cookie, CSRF token, role check.
2. Sensor to server: TLS, one key per sensor, strict validation.
3. Processes to database: a role with only the rights it needs, on a network without a route outside.
4. Outgoing webhooks: address check against internal targets, signed content.

## Threats and answers (STRIDE)

| | Threat | Answer |
|---|---|---|
| **S** | Guessing or reusing passwords | Argon2id, password policy, lockout for 15 minutes after 5 failures, rate limits, two-factor sign-in (can be required for admins) |
| **S** | Finding out which accounts exist | Same message, same work and same lockout for unknown names |
| **S** | Stolen session cookie | `HttpOnly`, `Secure`, `SameSite=Strict`; 15 minutes of validity; reuse of an old refresh token ends the whole session; users see and end their sessions |
| **S** | Forged events | Key per sensor, stored as a hash, revocable at once |
| **T** | Requests from other websites | CSRF token bound to the session; strict CORS |
| **T** | SQL injection | Parameterised queries only; sort fields from a fixed list |
| **T** | Script in event text | React escapes all text; no raw HTML anywhere; the content policy allows only our own files, without inline code |
| **T** | Formulas in CSV exports | Risky first characters are neutralised |
| **T** | Extra fields such as `role` in a request | Unknown fields are rejected |
| **R** | "That was not me" | Every sensitive action is logged with person, address, result, and values before and after |
| **R** | Cleaning up the audit log | The application's database role cannot change or delete entries, and a trigger refuses it for the owner as well |
| **I** | Reading without permission | Role check on every route, tested as a matrix of every route and role; other people's objects answer 404 |
| **I** | Secrets in logs, errors or git | Redaction in logs, generic errors with a request ID, secret scan in CI, configuration errors that never show values |
| **I** | Webhooks used to reach internal systems | The target is resolved once, refused if private, and that same address is used; no redirects |
| **D** | Flood of events | Batch, size and rate limits; the detector works separately from requests |
| **D** | Flood of alerts | One alert per problem; digest after 10 messages per minute and channel |
| **D** | Many open streams | Five per account; queues have a fixed size |
| **E** | Analyst becomes admin | Role is read from the database on each request; only admins change roles, and the last admin cannot be removed |
| **E** | Breaking out of a container | No root, read-only files, no capabilities, no privilege gain |

## Accepted risks

- **The database owner is trusted.** A person with the owner password and access to the server can remove the trigger. To guard against that, send the audit export to a system they do not control.
- **A valid sensor key can lie.** It can report false events for any address. Look at what an address did before blocking it: the blocklist is therefore filled only by people.
- **Locking somebody out.** Five wrong passwords lock a known name for 15 minutes. An admin can unlock it; a rate limit slows the attempt.
- **Hidden volume.** An attacker who stays below every threshold is not detected by rules alone. Risk scores and distributed rules narrow the gap but do not close it.
- **`.env` is a plain file** on the server. Restrict it to its owner, or supply the variables from a secret store.
