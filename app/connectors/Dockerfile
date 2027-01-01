FROM python:3.14.11-slim-trixie

WORKDIR /app

# Install uv directly
RUN pip install --no-cache-dir pip==26.2.2 uv==0.13.5

COPY pyproject.toml uv.lock ./

RUN uv sync --locked --no-dev --no-install-project --no-cache
ENV PATH="/app/.venv/bin:${PATH}"

COPY . .

CMD ["python", "main.py"]
