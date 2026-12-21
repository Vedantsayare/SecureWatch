import { useState } from "react";

import { CopyButton, Payload } from "@/design/data";
import { Segmented } from "@/design/filters";

const url = () => window.location.origin;

const SNIPPETS = {
  python: () => `import os
from securewatch_sensor import SecureWatchClient, SecureWatchMiddleware

watch = SecureWatchClient("${url()}", api_key=os.environ["SECUREWATCH_API_KEY"])
app.add_middleware(SecureWatchMiddleware, client=watch)

# In your login handler:
watch.login_failed(request.client.host, username)
request.state.securewatch_reported = True`,
  node: () => `const { createSensor } = require("securewatch-sensor");

const watch = createSensor({
  url: "${url()}",
  apiKey: process.env.SECUREWATCH_API_KEY,
});
app.use(watch.middleware());

// In your login handler:
watch.loginFailed(req.ip, username);
res.locals.securewatchReported = true;`,
  logs: () => `SECUREWATCH_API_KEY=your-key python securewatch_logtail.py \\
  --file /var/log/caddy/access.log \\
  --url ${url()}`,
  curl: () => `curl ${url()}/api/v1/ingest/events \\
  -H "X-API-Key: $SECUREWATCH_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"events": [{
    "occurred_at": "'$(date -u +%Y-%m-%dT%H:%M:%SZ)'",
    "source_ip": "192.0.2.10",
    "event_type": "login_failed",
    "description": "Failed login for alice",
    "username": "alice"
  }]}'`,
};
type Language = keyof typeof SNIPPETS;

const NOTES: Record<Language, string> = {
  python: "For FastAPI, Starlette and any other ASGI application. The package is in sensors/python.",
  node: "For Express. The package is in sensors/node and has no dependencies.",
  logs: "Follows a Caddy or Nginx access log in JSON format. The script is in sensors/logtail.",
  curl: "For scripts and for a first test.",
};

export function Snippets() {
  const [language, setLanguage] = useState<Language>("python");
  const text = SNIPPETS[language]();
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-4">
        <Segmented
          label="Language"
          value={language}
          onChange={setLanguage}
          options={[
            { value: "python", label: "Python" },
            { value: "node", label: "Node" },
            { value: "logs", label: "Log files" },
            { value: "curl", label: "curl" },
          ]}
        />
        <CopyButton text={text} />
      </div>
      <p className="text-table text-ink-2">{NOTES[language]}</p>
      <Payload>{text}</Payload>
    </div>
  );
}
