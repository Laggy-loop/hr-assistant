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

# Serve stage
FROM nginx:alpine

COPY infra/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
