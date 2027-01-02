# One image for every backend process; the command selects which one runs.
FROM ghcr.io/astral-sh/uv:0.13.17 AS uv

FROM python:3.14-slim-trixie AS base
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
# Pango and fonts, for the PDFs that WeasyPrint makes of exported pages.
RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
        fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 1000 --create-home app

FROM base AS deps
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

FROM base AS runtime
COPY --from=deps /srv/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app

# Compose syncs source changes into this stage, so the user must be able to write to it.
FROM runtime AS dev
RUN chown -R app:app /srv/app /srv/migrations
USER app

FROM runtime AS prod
# The app runs from its own environment; the base image's pip, with the packages it vendors, is
# not needed and only adds findings to the image scan.
RUN rm -rf /usr/local/lib/python3.14/site-packages/pip /usr/local/lib/python3.14/site-packages/pip-* \
    /usr/local/bin/pip /usr/local/bin/pip3*
# The commit the image was built from, for error reports.
ARG RELEASE
ENV RELEASE=${RELEASE}
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
