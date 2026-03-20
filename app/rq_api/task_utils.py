import os
import json
import configparser
from functools import partial
from rq import get_current_job
from datetime import datetime, timezone


def update_job_meta(key, val):
    job = get_current_job()
    if job:
        job.meta[key] = val
        job.save_meta()
    else:
        job = 'NoBroker'
    print(f'{job}.meta[{key}] = {val}')


def parse_spec_configs(path, tier):
    assert os.path.exists(path)
    config = configparser.ConfigParser()
    config.read(path)
    return dict(config[tier])


def new_node_name(prefix):
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    node_name = f"{prefix}{timestamp}"
    return node_name


####################################
# task wrapper with DB status sync
####################################
import psycopg
import traceback

db_url = os.getenv('DB_URL', 'postgresql://postgres:postgres@localhost:5432/backend_db')


def db_create_tables_if_not_exists():
    tables = ['ProvisionVPS', 'ProvisionBkt', 'ProvisionEnv']
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        for table in tables:
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS "{table}" (
                    id SERIAL PRIMARY KEY,
                    user_uid INTEGER NOT NULL,
                    init_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_timestamp TIMESTAMP WITH TIME ZONE,
                    task_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    params JSONB,
                    result JSONB
                )
            """)
        conn.commit()
    print(f"Tables ensured: {', '.join(tables)}")


def db_add_provision_record(table, user_uid, task_name):
    init_timestamp = datetime.now(timezone.utc)
    with psycopg.connect(db_url) as conn, conn.cursor() as cur:
        cur.execute(
            f"""INSERT INTO "{table}"
                (user_uid, init_timestamp, last_timestamp, task_name, status, params, result)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user_uid, init_timestamp, None, task_name, "provisioning", None, None)
        )
        rid = cur.fetchone()[0] # Record ID
    return rid


def db_update_status(table, record_id, key, val):
    last_timestamp = datetime.now(timezone.utc)
    try:
        with psycopg.connect(db_url) as conn, conn.cursor() as cur:
            cur.execute(
                f'UPDATE "{table}" SET {key}=%s, last_timestamp=%s WHERE id=%s',
                (val, last_timestamp, record_id)
            )
    except Exception as e:
        print(f"Failed to update {table}:{record_id}: {e}")


def task_with_db_sync(table, rid, articifical_failure,
                      task_func, *args, **kwargs):
    db_update_status(table, rid, 'params', json.dumps(kwargs))
    if articifical_failure: raise RuntimeError("Articifical Failure")
    result = task_func(*args, **kwargs)
    db_update_status(table, rid, 'result', json.dumps(result))
    return result


def task_with_db_mark_success(job, connection, result, *args, **kwargs):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_status(table, rid, 'status', 'success')


def task_with_db_mark_failure(job, connection, type, value, tb):
    table, rid = job.meta.get('table'), job.meta.get('rid')
    db_update_status(table, rid, 'status', 'failure')

    error_trace = {
        "type": type.__name__,
        "message": str(value),
        "traceback": "".join(traceback.format_exception(type, value, tb))
    }
    db_update_status(table, rid, 'result', json.dumps(error_trace))


def task_wrap(table, user_uid, task_func, articifical_failure=False):
    # add record before actual provisioning to be able to track resources.
    func = task_func.func if hasattr(task_func, "func") else task_func
    rid = db_add_provision_record(table, user_uid, func.__name__)
    return dict(
        task=partial(task_with_db_sync, table, rid, articifical_failure, task_func),
        on_success=task_with_db_mark_success,
        on_failure=task_with_db_mark_failure,
        meta=dict(table=table, rid=rid)
    )
