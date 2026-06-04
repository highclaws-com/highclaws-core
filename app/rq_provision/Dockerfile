FROM smallstep/step-cli:latest AS step-cli
FROM python:3.12-slim
COPY --from=step-cli /usr/local/bin/step /usr/local/bin/step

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
