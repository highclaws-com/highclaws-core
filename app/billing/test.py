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
    mode.add_argument("--plan-id", type=int)
    mode.add_argument("--delete", action="store_true")
    mode.add_argument("--reset-trial-usage", action="store_true")
    mode.add_argument("--reset-provisions", action="store_true")
    parser.add_argument("--quantity", type=int, default=1)
    parser.add_argument("--status", default="active")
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

            billing.upsert_subscription(
                cur,
                args.uid,
                args.plan_id,
                args.plan_id,
                args.quantity,
                MockSubscription(args.uid, args.quantity, args.status, args.months),
            )
            conn.commit()

            print(
                "Mocked subscription: "
                f"uid={args.uid}, "
                f"plan_id={args.plan_id}, "
                f"status={args.status}, "
                f"quantity={args.quantity}"
            )


if __name__ == "__main__":
    main()
