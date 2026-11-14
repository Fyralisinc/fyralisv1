# Development qualification image; not the signed release artifact.
FROM python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b
COPY .venv/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY src /app/src
COPY migrations /app/migrations
COPY scripts /app/scripts
COPY deploy/release /app/deploy/release
WORKDIR /app
ENV PYTHONPATH=/app/src:/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "fyralis.app.cli", "version"]
