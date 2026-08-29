FROM smallstep/step-cli:latest AS step-cli
FROM docker:27-cli AS docker-cli
FROM python:3.12-slim
COPY --from=step-cli /usr/local/bin/step /usr/local/bin/step
# Localhost integration tests use these clients with the mounted host Docker socket.
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl netcat-openbsd openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

COPY pyproject.toml .

RUN uv pip compile pyproject.toml -o requirements.txt && \
    uv pip install --system -r requirements.txt && \
    uv cache clean

COPY . .
CMD ["python", "main.py"]
