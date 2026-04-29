FROM python:3.12-slim

WORKDIR /app

# Install uv directly
RUN pip install --no-cache-dir uv

COPY pyproject.toml .

RUN uv pip compile pyproject.toml -o requirements.txt && \
    uv pip install --system -r requirements.txt

COPY . .

CMD ["python", "main.py"]