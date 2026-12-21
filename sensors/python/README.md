# SecureWatch sensor for Python

```python
from securewatch_sensor import SecureWatchClient, SecureWatchMiddleware

watch = SecureWatchClient("https://watch.example.com", api_key=os.environ["SECUREWATCH_API_KEY"])
app.add_middleware(SecureWatchMiddleware, client=watch)

# In your login handler:
watch.login_failed(request.client.host, username)
request.state.securewatch_reported = True
```

The middleware reports 401, 403, 404 and 429 responses and requests that carry an injection
payload. Events are sent from a background task. If SecureWatch is unreachable they are buffered
(5,000 by default) and the oldest are dropped after that; your application is never slowed down.

Behind a reverse proxy, set `ip_header="x-forwarded-for"` only if the proxy overwrites that header.
