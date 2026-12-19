FROM ghcr.io/astral-sh/uv:0.13.17-python3.14-trixie-slim
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen
COPY *.py ./
CMD ["uvicorn", "gateway:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--ws-per-message-deflate", "false"]
