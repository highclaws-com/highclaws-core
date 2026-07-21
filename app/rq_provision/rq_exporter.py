"""
Minimal RQ Prometheus Exporter.

Reads RQ metrics directly from Redis keys (ZCARD/LLEN/SMEMBERS)
without importing rq or calling any registry cleanup methods.

This avoids the rq version mismatch bug where an older rq's
DeferredJobRegistry.cleanup() destroys deferred jobs scored
by a newer rq version.
"""

import os
import sys
import signal
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler

from redis import Redis


logger = logging.getLogger("rq_exporter")


def generate_metrics(r):
    lines = []

    # --- rq_workers ---
    worker_keys = r.smembers("rq:workers")
    lines.append("# HELP rq_workers RQ workers")
    lines.append("# TYPE rq_workers gauge")
    for wkey in worker_keys:
        wkey_str = wkey.decode() if isinstance(wkey, bytes) else wkey
        data = r.hgetall(wkey_str)
        if not data:
            continue
        name = wkey_str.removeprefix("rq:worker:")
        state = (data.get(b"state", b"unknown")).decode()
        queues = (data.get(b"queues", b"")).decode()
        lines.append(f'rq_workers{{name="{name}",state="{state}",queues="{queues}"}} 1')

    # --- rq_jobs ---
    queue_keys = r.smembers("rq:queues")
    lines.append("# HELP rq_jobs RQ jobs by state")
    lines.append("# TYPE rq_jobs gauge")
    for qkey in queue_keys:
        qkey_str = qkey.decode() if isinstance(qkey, bytes) else qkey
        qname = qkey_str.removeprefix("rq:queue:")
        queued = r.llen(f"rq:queue:{qname}")
        started = r.zcard(f"rq:started:{qname}")
        failed = r.zcard(f"rq:failed:{qname}")
        lines.append(f'rq_jobs{{queue="{qname}",status="queued"}} {queued}')
        lines.append(f'rq_jobs{{queue="{qname}",status="started"}} {started}')
        lines.append(f'rq_jobs{{queue="{qname}",status="failed"}} {failed}')

    lines.append("")
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    redis_conn = None

    def do_GET(self):
        if self.path == "/metrics":
            try:
                body = generate_metrics(self.redis_conn)
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode())
            except Exception as e:
                logger.exception("Error generating metrics")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    logging.basicConfig(level=logging.INFO)
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")

    Handler.redis_conn = Redis.from_url(redis_url)
    Handler.redis_conn.ping()
    logger.info("Listening on :9726, redis=%s", redis_url)

    HTTPServer(("0.0.0.0", 9726), Handler).serve_forever()
