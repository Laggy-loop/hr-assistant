# Frontend container: PRODUCTION build served by nginx (multi-stage).
# The Vite dev server caused intermittent SIGBUS crashes in-container on
# memory-constrained hosts (2026-11-21); nginx serves the static build and
# proxies /api + /dev to the backend (see infra/nginx.conf).

FROM node:22-alpine AS build

WORKDIR /app

# Cache layer: install dependencies first from the lockfile.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./
RUN npm run build

# Serve stage: nginx with envsubst template support. API_UPSTREAM env var
# selects the backend (api:8000 in compose; host.docker.internal:8000 when the
# api runs on the host - this machine cannot load the e5 model inside the
# memory-capped WSL VM, see docs/GETTING-STARTED-fa.md).
FROM nginx:alpine

COPY infra/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
