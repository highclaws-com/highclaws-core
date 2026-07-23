#!/usr/bin/env bash
set -e

container=$(docker ps -q \
    --filter "label=com.docker.swarm.service.name=${1:-swarm-1}_rq_api" |
    head -1)

docker exec -i "$container" python - <<'PY'
import psycopg
from psycopg.rows import dict_row

from task_provision_proxy import task_provision_mtls_proxy
from task_utils import db_url


with psycopg.connect(db_url, row_factory=dict_row) as conn, \
        conn.cursor(name="sandboxes") as rows:
    rows.execute("""
        SELECT s.user_uid, v.result
        FROM "Sandbox" s
        JOIN "ProvisionVPS" v USING (provision_id)
        JOIN "ProvisionProxy" p USING (provision_id)
        WHERE s.status = 'success'
          AND v.status = 'success'
          AND p.status = 'success'
    """)

    for row in rows:
        result = task_provision_mtls_proxy(
            meta={"user_uid": row["user_uid"]},
            dep_result={"ProvisionVPS": row["result"]},
        )
        print(f"Restored: {result['host']}")
PY
