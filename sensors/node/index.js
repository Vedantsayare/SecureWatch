"use strict";
/**
 * SecureWatch sensor for Express. No dependencies.
 *
 *   const { createSensor } = require("securewatch-sensor");
 *   const watch = createSensor({ url, apiKey: process.env.SECUREWATCH_API_KEY });
 *   app.use(watch.middleware());
 *   // in the login handler:
 *   watch.loginFailed(req.ip, username);
 *   res.locals.securewatchReported = true;
 *
 * emit() never throws and never waits. When SecureWatch is unreachable, events are buffered
 * and the oldest are dropped once the buffer is full.
 */

const BY_STATUS = {
  401: ["unauthorized_access", "Sign-in required for"],
  403: ["forbidden_access", "Refused access to"],
  404: ["not_found_enum", "Page not found:"],
  429: ["rate_limit_exceeded", "Request rate limit reached on"],
};

const SIGNATURES = [
  ["sql_injection_attempt", "SQL injection", /'\s*(or|and)\s+['\d]|union\s+(all\s+)?select|;\s*drop\s+table|sleep\(\d/i],
  ["xss_attempt", "Script injection", /<\s*script|javascript:|\bon(error|load|mouseover)\s*=/i],
  ["path_traversal_attempt", "Path traversal", /(\.\.[/\\]){2,}|\/etc\/passwd|win\.ini/i],
];

const LIMITS = { description: 1000, endpoint: 1000, username: 128, user_agent: 400 };

function decode(url) {
  try {
    return decodeURIComponent(url.replace(/\+/g, " "));
  } catch {
    return url;
  }
}

function createSensor({ url, apiKey, flushMs = 500, batchSize = 100, maxBuffer = 5000, fetch: send = fetch }) {
  if (!url || !apiKey) throw new Error("createSensor needs url and apiKey");
  const endpoint = `${url.replace(/\/$/, "")}/api/v1/ingest/events`;
  const buffer = [];
  let timer = null;
  let delay = flushMs;
  let dropped = 0;

  function schedule() {
    if (timer) return;
    timer = setTimeout(async () => {
      timer = null;
      await flush();
      if (buffer.length) schedule();
    }, delay);
    timer.unref?.();
  }

  async function flush() {
    while (buffer.length) {
      const batch = buffer.splice(0, Math.min(batchSize, 500));
      let status = 0;
      try {
        const response = await send(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-API-Key": apiKey },
          body: JSON.stringify({ events: batch }),
          signal: AbortSignal.timeout(5000),
        });
        status = response.status;
      } catch {
        status = 0;
      }
      if (status === 0 || status === 429 || status >= 500) {
        const room = Math.max(maxBuffer - buffer.length, 0);
        const kept = room ? batch.slice(-room) : [];
        dropped += batch.length - kept.length;
        buffer.unshift(...kept);
        delay = Math.min(delay * 2, 30000);
        return;
      }
      if (status >= 400) dropped += batch.length;
      delay = flushMs;
    }
  }

  function emit(eventType, sourceIp, description, fields = {}) {
    const event = {
      occurred_at: new Date().toISOString(),
      event_type: eventType,
      source_ip: String(sourceIp).replace(/^::ffff:/, ""),
      description,
    };
    for (const [name, value] of Object.entries(fields)) {
      if (value !== undefined && value !== null) event[name] = value;
    }
    for (const [name, limit] of Object.entries(LIMITS)) {
      if (typeof event[name] === "string") event[name] = event[name].replaceAll("\0", "").slice(0, limit);
    }
    if (buffer.length >= maxBuffer) {
      buffer.shift();
      dropped += 1;
    }
    buffer.push(event);
    schedule();
  }

  function middleware() {
    return (req, res, next) => {
      res.on("finish", () => {
        const decoded = decode(req.originalUrl || req.url);
        const path = decoded.split("?")[0];
        const fields = {
          endpoint: decoded,
          http_method: req.method,
          status_code: res.statusCode,
          user_agent: req.headers["user-agent"],
        };
        const ip = req.ip || req.socket.remoteAddress;
        const hit = SIGNATURES.find(([, , pattern]) => pattern.test(decoded));
        if (hit) {
          emit(hit[0], ip, `${hit[1]} in request: ${decoded}`, fields);
        } else if (BY_STATUS[res.statusCode] && !res.locals?.securewatchReported) {
          const [type, text] = BY_STATUS[res.statusCode];
          emit(type, ip, `${text} ${path}`, fields);
        }
      });
      next();
    };
  }

  return {
    emit,
    flush,
    middleware,
    loginFailed: (ip, username, fields) =>
      emit("login_failed", ip, `Failed sign-in for ${username}`, { username, ...fields }),
    loginSuccess: (ip, username, fields) =>
      emit("login_success", ip, `${username} signed in`, { username, ...fields }),
    get dropped() {
      return dropped;
    },
    get pending() {
      return buffer.length;
    },
  };
}

module.exports = { createSensor };
