# Frontend container: Node dev server (Vite). For the demo, dev server is fine;
# a production build (nginx) can be added later without changing the compose contract.

# node:22-slim layers were corrupted on first extraction (low-memory machine, 2026-11-19);
# alpine uses a different, verified layer set.
FROM node:22-alpine

WORKDIR /app

# Cache layer: install dependencies first from the lockfile.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
