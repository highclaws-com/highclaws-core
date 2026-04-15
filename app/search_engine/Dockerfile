# ---------------------------------------------------
# Stage 1: Build the Rust Tantivy FTS Daemon
# ---------------------------------------------------
FROM rust:1.85-slim as rust-builder

WORKDIR /usr/src/tantivy_daemon

# Copy Rust project files
COPY tantivy_daemon/Cargo.toml .
COPY tantivy_daemon/src ./src

# Build the release binary
RUN apt-get update && apt-get install -y pkg-config libssl-dev git && \
    cargo build --release && \
    cp target/release/tantivy_daemon /usr/local/bin/tantivy_daemon && \
    rm -rf /usr/src/tantivy_daemon

# ---------------------------------------------------
# Stage 2: Final Python Image
# ---------------------------------------------------
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    supervisor \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy the compiled Rust binary from Stage 1
COPY --from=rust-builder /usr/local/bin/tantivy_daemon /usr/local/bin/tantivy_daemon

# Install Python dependencies
# Including psycopg binary for fast postgres access
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

WORKDIR /app

# Copy Python application source code
COPY src/ /app/src/

# Set Python path to easily run scripts from anywhere
ENV PYTHONPATH=/app/src

# Create a Supervisor configuration file to run both the Tantivy Daemon and the Python Hybrid Search API
RUN mkdir -p /var/log/supervisor && \
    echo "[supervisord]" > /etc/supervisor/conf.d/supervisord.conf && \
    echo "nodaemon=true" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "logfile=/var/log/supervisor/supervisord.log" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "pidfile=/var/run/supervisord.pid" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "[program:tantivy]" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "command=/usr/local/bin/tantivy_daemon" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "directory=/app" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "autostart=true" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "autorestart=true" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "stderr_logfile=/var/log/supervisor/tantivy.err.log" >> /etc/supervisor/conf.d/supervisord.conf && \
    echo "stdout_logfile=/var/log/supervisor/tantivy.out.log" >> /etc/supervisor/conf.d/supervisord.conf

# When we add the Python search API (e.g., FastAPI), we'll append it to the supervisor config here
# echo "[program:python_api]" >> /etc/supervisor/conf.d/supervisord.conf
# echo "command=uvicorn src.api:app --host 0.0.0.0 --port 8000" >> /etc/supervisor/conf.d/supervisord.conf

# Start Supervisor to launch the daemons
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
