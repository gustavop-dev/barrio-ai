# Build context externo; --build-context formulario=../infra/src/team_backend.
# Copy exactly the pure form reader. No backend settings, connectors, cookies or profiles enter this image.
FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONPATH=/app \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright ANONYMIZED_TELEMETRY=false DO_NOT_TRACK=1
COPY pyproject.toml ./
# The exact browser-use pin is intentional. uv.lock could not be resolved in the offline development sandbox.
RUN pip install --no-cache-dir uv && uv sync --no-dev \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home app \
 && mkdir -p /datos /app/team_backend && chown app:app /datos
COPY --from=formulario formularios_empleo.py ./team_backend/formularios_empleo.py
COPY externo ./externo
ENV EXTERNO_HOST=0.0.0.0 EXTERNO_DATOS=/datos
USER app
CMD ["python", "-m", "externo"]
