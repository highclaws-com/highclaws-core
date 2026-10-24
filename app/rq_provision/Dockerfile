FROM smallstep/step-cli:0.31.0 AS step-cli
FROM docker:29.9.2-cli AS docker-cli
FROM python:3.14.9-slim-trixie
COPY --from=step-cli /usr/local/bin/step /usr/local/bin/step
# Localhost integration tests use these clients with the mounted host Docker socket.
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl netcat-openbsd openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pip==26.2.2 uv==0.13.5

COPY pyproject.toml uv.lock ./

RUN uv sync --locked --no-dev --no-install-project --no-cache
ENV PATH="/app/.venv/bin:${PATH}"

COPY . .
CMD ["python", "main.py"]
