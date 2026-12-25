FROM node:24-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN TWIGGY_SINGLE_SERVICE=1 npm run build
RUN npm prune --omit=dev

FROM python:3.11-slim-bookworm
WORKDIR /app
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=frontend /build/frontend /app/frontend
COPY deploy/start.py deploy/start.py
ENV PYTHONUNBUFFERED=1 PORT=10000
ENTRYPOINT ["python", "deploy/start.py"]
