FROM python:3.14-slim
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.26
ENV UV_PROJECT_ENVIRONMENT=/app/.venv
ENV PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev
COPY api.py scoring.py store.py seed_interests.py demo.py ./
CMD ["python", "api.py", "--host", "0.0.0.0"]
