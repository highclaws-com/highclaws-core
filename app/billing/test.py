import argparse
import time

import psycopg
from psycopg.rows import dict_row

import main as billing


class MockSubscription:
    def __init__(self, uid: int, quantity: int, status: str, months: int):
        now = int(time.time())
        cycle_end = now + months * 30 * 24 * 60 * 60
        self.id = f"sub_mock_uid_{uid}"
        self.customer = f"cus_mock_uid_{uid}"
        self.status = status
        self.cancel_at_period_end = False
        self.items = type("Items", (), {
            "data": [type("Item", (), {
                "current_period_start": now,
                "current_period_end": cycle_end,
            })()]
        })()

    def _to_dict_recursive(self):
        return {
            "id": self.id,
            "customer": self.customer,
            "status": self.status,
            "cancel_at_period_end": self.cancel_at_period_end,
        }


def main():
    parser = argparse.ArgumentParser(
        description="Mock a local Billing subscription for UI/manual testing."
    )
    parser.add_argument("--uid", type=int, default=1)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan-name")
    mode.add_argument("--delete", action="store_true")
    mode.add_argument("--reset-trial-usage", action="store_true")
    mode.add_argument("--exhaust-trial", type=int, metavar="SECONDS",
                       help="Backdate month_trial_started_at so only SECONDS remain")
    mode.add_argument("--reset-provisions", action="store_true")
    parser.add_argument("--quantity", type=int, default=1)
    parser.add_argument("--set-status", default="active")
    parser.add_argument("--months", type=int, default=1)
    args = parser.parse_args()

    # Keep this helper DB-only; production upsert also publishes S3 quota files.
    billing.quota_assign_user_s3_budget = lambda cur, usage, total: usage

    with psycopg.connect(billing.DB_URL) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if args.reset_provisions:
                deleted = {}
                for table in (
                    "SandboxReload",
                    "SandboxExclusiveKey",
                    "ModelKeys",
                    "ProvisionProxy",
                    "ProvisionVPS",
                    "ProvisionBkt",
                    "Sandbox",
                ):
                    cur.execute(f'DELETE FROM "{table}" WHERE user_uid = %s', (args.uid,))
                    deleted[table] = cur.rowcount
                conn.commit()
                print(f"Reset local provisions for uid={args.uid}: {deleted}")
                return

            if args.reset_trial_usage:
                cur.execute(
                    '''
                    UPDATE "BillingUsage"
                    SET month_trial_started_at = NULL
                    WHERE uid = %s
                      AND period_closed_at IS NULL
                    ''',
                    (args.uid,),
                )
                conn.commit()
                print(
                    f"Reset local VPS trial usage for uid={args.uid}: "
                    f"updated={cur.rowcount}"
                )
                return

            if args.exhaust_trial is not None:
                # Backdate month_trial_started_at so that only `args.exhaust_trial`
                # seconds of trial quota remain.  The billing endpoint computes
                # trial_used_seconds = now() - month_trial_started_at, and compares
                # it against monthly_trial_seconds from the plan.  So we set:
                #   month_trial_started_at = now() - (monthly_trial_seconds - remaining)
                cur.execute('''
                    UPDATE "BillingUsage" usage
                    SET month_trial_started_at = now() - (
                        (
                          plan.monthly_quota__trial_hours
                          + COALESCE((sub.bonus->>'trial_hours_addition')::integer, 0)
                        ) * interval '1 hour'
                        - %s * interval '1 second'
                    )
                    FROM "BillingSubs" sub
                    JOIN "BillingPlans" plan ON sub.plan_id = plan.id
                    WHERE usage.sub_id = sub.id
                      AND usage.uid = %s
                      AND usage.period_closed_at IS NULL
                      AND plan.price_cents = 0
                      AND plan.monthly_quota__trial_hours IS NOT NULL
                ''', (args.exhaust_trial, args.uid))
                conn.commit()
                print(
                    f"Backdated trial for uid={args.uid}: "
                    f"{args.exhaust_trial}s remaining (updated={cur.rowcount})"
                )
                return

            if args.delete:
                cur.execute(
                    '''
                    WITH deleted_usage AS (
                        DELETE FROM "BillingUsage"
                        WHERE sub_id IN (
                            SELECT id FROM "BillingSubs" WHERE uid = %s
                        )
                    )
                    DELETE FROM "BillingSubs"
                    WHERE uid = %s
                    ''',
                    (args.uid, args.uid),
                )
                conn.commit()
                print(f"Deleted local billing subscription for uid={args.uid}")
                return

            cur.execute(
                '''
                SELECT * FROM "BillingPlans"
                WHERE price_internal_key = %s
                ''',
                (args.plan_name,),
            )
            plan = cur.fetchone()
            if not plan:
                raise ValueError(f"Plan not found: {args.plan_name}")

            billing.upsert_subscription(
                cur,
                args.uid,
                plan["id"],
                plan["id"],
                args.quantity,
                MockSubscription(args.uid, args.quantity, args.set_status, args.months),
            )
            conn.commit()

            print(
                "Mocked subscription: "
                f"uid={args.uid}, "
                f"plan_name={args.plan_name}, "
                f"status={args.set_status}, "
                f"quantity={args.quantity}"
            )


if __name__ == "__main__":
    main()
