import json
import math
import os
from collections import defaultdict

import psycopg
from psycopg.rows import dict_row
from s3 import create_s3_client, query_s3_usage_cents, publish_s3_quota_file
from s3 import mock_s3_usage as mock_s3_usage_file

DB_URL = os.environ["DB_URL"]
# Provider prefix of model_pricing.json keys: alias "pool-flash" is
# billed as "{MODEL_POOL_PROVIDER}/pool-flash".
MODEL_POOL_PROVIDER = os.environ.get("MODEL_POOL_PROVIDER")


def quota_refresh_s3_usage_batched(s3_client, last_usage_id, limit=100):
    """ To be called by background worker(s) """
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            query = '''
                SELECT id, uid, sub_id, month_start, month_end,
                       used_quota__s3_cents
                FROM "BillingUsage"
                WHERE period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
                  AND id > %s
                ORDER BY id ASC
                FOR UPDATE SKIP LOCKED
                LIMIT %s
            '''
            cur.execute(query, (last_usage_id, limit))
            rows = cur.fetchall()
            if not rows and last_usage_id:
                cur.execute(query, (0, limit))
                rows = cur.fetchall()

            changed_usage = []
            for row in rows:
                used_quota__s3_cents, stats_key = query_s3_usage_cents(
                    s3_client,
                    row["uid"], row["sub_id"],
                    row["month_start"], row["month_end"],
                )

                if used_quota__s3_cents != row["used_quota__s3_cents"]:
                    print(f"[fetch updated S3 usage] {stats_key}", flush=True)
                    changed_usage.append((row["id"], used_quota__s3_cents))

            last_usage_id = rows[-1]["id"] if rows else 0
            if not changed_usage:
                return [], last_usage_id

            print(changed_usage, flush=True)
            ids, used_s3_cents = zip(*changed_usage)
            cur.execute(
                '''
                UPDATE "BillingUsage" AS usage
                SET used_quota__s3_cents = refreshed.used_s3_cents
                FROM unnest(%s::integer[], %s::integer[])
                     AS refreshed(id, used_s3_cents)
                WHERE usage.id = refreshed.id
                RETURNING usage.id
                ''',
                (list(ids), list(used_s3_cents)),
            )
            updated_rows = cur.fetchall()
            conn.commit()
            return updated_rows, last_usage_id


def quota_assign_user_s3_budget(cur, usage, total_quota_s3_cents):
    if usage["period_closed_at"] is not None:
        return usage

    publish_s3_quota_file(
        usage["uid"],
        usage["sub_id"],
        usage["month_start"],
        usage["month_end"],
        total_quota_s3_cents,
    )
    return usage


def _quota_close_usage_before(cur, uid, sub_id, period_start):
    cur.execute(
        '''
        SELECT *
        FROM "BillingUsage"
        WHERE uid = %s
          AND sub_id = %s
          -- Use < instead of <= so we don't accidentally close the current active period
          -- when handling a mid-cycle update (where period_start equals the active month_start)
          AND month_start < %s
          AND period_closed_at IS NULL
        ORDER BY month_end
        FOR UPDATE
        ''',
        (uid, sub_id, period_start)
    )
    s3_client = create_s3_client()
    for row in cur.fetchall():
        used_quota__s3_cents, _ = query_s3_usage_cents(
            s3_client, uid, sub_id, row["month_start"], row["month_end"],
        )
        cur.execute(
            '''
            UPDATE "BillingUsage"
            SET used_quota__s3_cents = %s,
                period_closed_at = now()
            WHERE id = %s
            RETURNING *
            ''',
            (used_quota__s3_cents, row["id"])
        )


def _quota_upsert_usage(
    cur, uid, sub_id, month_start, month_end
):
    cur.execute(
        '''
        INSERT INTO "BillingUsage" (uid, sub_id, month_start, month_end)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (sub_id, month_start) DO UPDATE
        SET month_end = EXCLUDED.month_end
        WHERE "BillingUsage".period_closed_at IS NULL
        RETURNING *
        ''',
        (uid, sub_id, month_start, month_end)
    )
    usage = cur.fetchone()

    if usage is None:
        cur.execute(
            '''
            SELECT *
            FROM "BillingUsage"
            WHERE sub_id = %s
              AND month_start = %s
            ''',
            (sub_id, month_start)
        )
        usage = cur.fetchone()

    return usage


def quota_rolling(cur, uid, sub_id, cycle_start, cycle_end, close_current=False):
    usage = _quota_upsert_usage(cur, uid, sub_id, cycle_start, cycle_end)
    close_before_time = cycle_end if close_current else cycle_start
    _quota_close_usage_before(cur, uid, sub_id, close_before_time)
    return usage


def mock_s3_usage(uid, used_s3_cents):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT uid, sub_id, month_start
                FROM "BillingUsage"
                WHERE uid = %s
                  AND period_closed_at IS NULL
                  AND month_start <= now()
                  AND month_end > now()
                ORDER BY month_start DESC
                LIMIT 1
                ''',
                (uid,)
            )
            usage = cur.fetchone()

    if usage is None:
        raise ValueError(f"No active billing usage found for uid {uid}")

    return mock_s3_usage_file(
        usage["uid"],
        usage["sub_id"],
        usage["month_start"],
        used_s3_cents,
    )


def calculate_model_usage_cost(
    used_model_tokens,
    plan_quantity,
    plan_name,
    model_quota_dollars_addition=0,
):
    with open(
        os.environ.get("MODEL_PRICING_PATH", "/app/model_pricing.json"),
        encoding="utf-8",
    ) as f:
        pricing = json.load(f)

    used_microdollars = 0
    for model, used in used_model_tokens.items():
        model_pricing = pricing.get(model, pricing["_"])
        used_microdollars += (
            used.get("input_tokens", 0) * model_pricing["input_price"]
            + used.get("cache_read_tokens", 0)
            * model_pricing.get("cache_read_price", model_pricing["input_price"])
            + used.get("cache_write_tokens", 0)
            * model_pricing.get("cache_write_price", model_pricing["input_price"])
            + used.get("output_tokens", 0) * model_pricing["output_price"]
        )

    plan_quota = pricing["quota_per_plan_quantity"]
    return {
        "used_microdollars": math.ceil(used_microdollars),
        "quota_microdollars": (
            plan_quota.get(plan_name, plan_quota["_"])
            * plan_quantity
            + model_quota_dollars_addition * 1_000_000
        ),
        "pricing": pricing,
    }


def get_user_model_quota(uid: int):
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                '''
                SELECT
                    usage.used_quota__model_tokens,
                    sub.quantity AS plan_quantity,
                    plan.name AS plan_name,
                    usage.model_quota_dollars_addition
                FROM "BillingSubs" sub
                JOIN "BillingPlans" plan ON plan.id = sub.intended_plan_id
                JOIN "BillingUsage" usage ON usage.sub_id = sub.id
                    AND usage.period_closed_at IS NULL
                WHERE sub.uid = %s
                  AND sub.paygate_status IN ('active', 'trialing', 'past_due')
                ORDER BY usage.month_start DESC
                LIMIT 1
                ''',
                (uid,),
            )
            row = cur.fetchone()
            if row is None:
                return {
                    "used_quota__model_tokens": {},
                    "used_microdollars": 0,
                    "quota_microdollars": 0,
                }

    usage_cost = calculate_model_usage_cost(
        used_model_tokens=row["used_quota__model_tokens"],
        plan_quantity=row["plan_quantity"],
        plan_name=row["plan_name"],
        model_quota_dollars_addition=(
            row["model_quota_dollars_addition"]
        ),
    )
    return {
        "used_quota__model_tokens": row["used_quota__model_tokens"],
        "used_microdollars": usage_cost["used_microdollars"],
        "quota_microdollars": usage_cost["quota_microdollars"],
        "pricing": usage_cost["pricing"],
    }


def get_sandbox_model_quota(provision_id: str):
    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            '''
            SELECT user_uid
            FROM "Sandbox"
            WHERE provision_id = %s
              AND status NOT IN ('deleted', 'deleting', 'failure')
            ''',
            (provision_id,),
        )
        row = cur.fetchone()
        if row is None:
            return None

    return get_user_model_quota(row["user_uid"])


def _sum_model_usage_events(events):
    totals = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    for event in events:
        api_key = event.get("api_key")
        # Client-requested model name, not the upstream one CPA executed:
        # alias "pool-flash", not upstream "deepseek/deepseek-v4.1-flash".
        model = event.get("alias")
        if not api_key or not model:
            continue

        breakdown = event.get("token_breakdown") or {}
        input_tokens = breakdown.get("input") or {}
        output_tokens = breakdown.get("output") or {}
        tokens = {
            "input_tokens": max(0, input_tokens.get("uncached_tokens", 0)),
            "cache_read_tokens": max(0, input_tokens.get("cache_read_tokens", 0)),
            "cache_write_tokens": max(0, input_tokens.get("cache_write_tokens", 0)),
            "output_tokens": max(0, output_tokens.get("total_tokens", 0)),
        }
        for name, count in tokens.items():
            totals[api_key][f"{MODEL_POOL_PROVIDER}/{model}"][name] += count
    return totals


def _accumulate_model_usage(cur, totals):
    cur.execute(
        '''
            SELECT
                key.api_key,
                usage.id,
                usage.used_quota__model_tokens,
                sub.quantity,
                plan.name AS plan_name,
                usage.model_quota_dollars_addition
            FROM "ModelKeys" key
            JOIN "BillingUsage" usage ON usage.uid = key.user_uid
              AND usage.period_closed_at IS NULL
            JOIN "BillingSubs" sub ON sub.id = usage.sub_id
              AND sub.paygate_status IN ('active', 'trialing', 'past_due')
            JOIN "BillingPlans" plan ON plan.id = sub.intended_plan_id
            WHERE key.api_key = ANY(%s)
            ORDER BY usage.id
            FOR UPDATE OF usage
        ''',
        (list(totals),),
    )

    usage_by_id = {}
    for row in cur.fetchall():
        usage = usage_by_id.setdefault(
            row["id"],
            {
                "tokens": row["used_quota__model_tokens"] or {},
                "quantity": row["quantity"],
                "plan_name": row["plan_name"],
                "model_quota_dollars_addition": (
                    row["model_quota_dollars_addition"]
                ),
            },
        )
        for model, tokens in totals[row["api_key"]].items():
            model_usage = usage["tokens"].setdefault(model, {})
            for name, count in tokens.items():
                model_usage[name] = model_usage.get(name, 0) + count

    cur.executemany(
        '''UPDATE "BillingUsage"
            SET used_quota__model_tokens = %s::jsonb
            WHERE id = %s''',
        [
            (json.dumps(usage["tokens"]), usage_id)
            for usage_id, usage in usage_by_id.items()
        ],
    )

    return usage_by_id


def _over_quota_usage_ids(usage_by_id):
    over = []
    for usage_id, usage in usage_by_id.items():
        quota = calculate_model_usage_cost(
            usage["tokens"],
            usage["quantity"],
            usage["plan_name"],
            usage["model_quota_dollars_addition"],
        )
        if quota["used_microdollars"] > quota["quota_microdollars"]:
            over.append(usage_id)
    return over


def _db_revoke_model_keys(cur, usage_ids):
    if not usage_ids:
        return

    cur.execute(
        '''UPDATE "ModelKeys" key SET revoked_at=now()
            FROM "BillingUsage" usage
            WHERE usage.id=ANY(%s)
              AND key.user_uid=usage.uid
              AND key.revoked_at IS NULL''',
        (usage_ids,),
    )


def _db_record_model_key_usage(cur, totals):
    cur.execute(
        '''SELECT api_key, used_model_tokens FROM "ModelKeys"
            WHERE api_key = ANY(%s)
            FOR UPDATE''',
        (list(totals),),
    )
    key_updates = []
    for row in cur.fetchall():
        api_key = row["api_key"]
        tokens_dict = row["used_model_tokens"] or {}
        for model, tokens in totals[api_key].items():
            model_usage = tokens_dict.setdefault(model, {})
            for name, count in tokens.items():
                model_usage[name] = model_usage.get(name, 0) + count
        key_updates.append((json.dumps(tokens_dict), api_key))

    if key_updates:
        cur.executemany(
            '''UPDATE "ModelKeys"
                SET used_model_tokens = %s::jsonb
                WHERE api_key = %s''',
            key_updates,
        )


def accumulate_model_usage_batch(events):
    """Add a batch of CPA events to the current billing periods."""
    if not events:
        return

    samples = [
        {
            "model": event.get("model"),
            "alias": event.get("alias"),
            "token_breakdown": event.get("token_breakdown"),
            "has_api_key": bool(event.get("api_key")),
        }
        for event in events[:3]
    ]
    print(
        f"model usage batch: count={len(events)} samples={json.dumps(samples)}",
        flush=True,
    )

    totals = _sum_model_usage_events(events)
    if not totals:
        return

    with psycopg.connect(DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        _db_record_model_key_usage(cur, totals)
        usage_by_id = _accumulate_model_usage(cur, totals)
        over_quota = _over_quota_usage_ids(usage_by_id)
        _db_revoke_model_keys(cur, over_quota)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--used-s3-cents", type=int, required=True)
    args = parser.parse_args()

    print(mock_s3_usage(uid=args.uid, used_s3_cents=args.used_s3_cents))
