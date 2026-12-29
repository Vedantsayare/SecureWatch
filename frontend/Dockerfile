FROM node:26-alpine AS deps
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM deps AS dev
COPY . .
USER node
EXPOSE 5173
CMD ["npx", "vite"]

FROM deps AS build
COPY . .
RUN npm run build

FROM caddy:2-alpine AS prod
# A copied binary has no file capability. We listen on high ports and need no privilege,
# and the original would not start with "no-new-privileges".
RUN addgroup -g 10001 app && adduser -u 10001 -G app -D -H app \
 && cp /usr/bin/caddy /usr/local/bin/caddy-plain \
 && mkdir -p /data /config && chown -R app:app /data /config
COPY --from=build /srv/dist /srv/www
USER app
EXPOSE 8080 8443
CMD ["caddy-plain", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]
