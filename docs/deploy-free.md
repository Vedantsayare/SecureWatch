# Free hosting: Vercel, Render and Neon

| Part | Host | Free plan |
|---|---|---|
| Interface | Vercel | static site; `/api` is forwarded to Render ([frontend/vercel.json](../frontend/vercel.json)) |
| API and detector | Render | one web service, 512 MB, sleeps after about 15 idle minutes |
| PostgreSQL | Neon | 0.5 GB storage |

All three sign in with GitHub and need no card. Because the browser only talks to the Vercel
address, cookies, CSRF protection and the content security policy work unchanged.

## 1. Database on Neon

1. Create a project at neon.tech (PostgreSQL 16 or newer).
2. Open **Connect**, turn **Connection pooling off** and copy the connection string. Keep it
   private: it is the database owner's password.

## 2. Server on Render

1. At render.com choose **New → Blueprint** and pick this repository. Render reads
   [render.yaml](../render.yaml) and generates every secret itself.
2. Fill in the values it asks for:
   - `OWNER_DATABASE_URL`: the Neon connection string.
   - `APP_BASE_URL` and `CORS_ALLOWED_ORIGINS`: the Vercel address, for example
     `https://securewatch.vercel.app`.
   - `SMTP_*`: optional, for alert e-mails (for example Gmail with an app password).
3. When the deploy is live, `https://<service>.onrender.com/healthz` answers `ok`.

On each start, [app/run_all.py](../backend/app/run_all.py) prepares the database with the owner
login, then starts the detector and the API with the restricted `securewatch_app` login.

## 3. Interface on Vercel

1. Import the repository with **Root directory** `frontend`.
2. Put your Render address in the `/api` rewrite of [frontend/vercel.json](../frontend/vercel.json)
   and push.

## 4. First account

The free Render plan has no shell. Create the admin from your own computer, with Docker running,
against the same database (the password prompt is hidden):

```bash
cd backend
docker build --target prod -t securewatch-backend .
docker run --rm -it -e APP_ENV=development -e APP_BASE_URL=x -e CORS_ALLOWED_ORIGINS=x \
  -e APP_DB_USER=securewatch_app -e APP_DB_PASSWORD=unused -e JWT_SECRET=unused \
  -e CSRF_SECRET=unused -e TOTP_ENCRYPTION_KEY=unused -e BLOCKLIST_TOKEN=unused \
  -e DATABASE_URL="postgresql+psycopg://<owner>:<password>@<neon-host>/<db>?sslmode=require" \
  securewatch-backend python -m app.cli create-user --role admin
```

Only the account is written; the `unused` values are never stored.

## Limits

- After about 15 minutes without requests the server sleeps; the next visit wakes it in
  roughly a minute. A connected sensor or an open browser tab keeps it awake.
- Vercel may close long-lived live-update connections; the interface reconnects and replays
  what it missed.
