# Model Token Usage In A Time Window

`"BillingUsage".used_quota__model_tokens` only holds running totals per
billing period, so "who used the most tokens in the past 8 hours" is the
difference between the live totals and the totals in a database dump taken
at the start of the window:

```
uid 7 total now         1,000,000,000   (live database)
uid 7 total at 00:22      900,000,000   (dump taken at 00:22)
difference                100,000,000   <- tokens used since 00:22
```

## Pick the dump

`hc admin backup --db` saves dumps as `~/backend-db_<UTC time>.dump`
(see `scripts/db_bkup.sh`). The window starts at the dump's time, so pick the
one closest to the start you want, e.g. for "past 8 hours" at 10:57 EST:

```sh
ls -l ~/backend-db_*.dump
# backend-db_20261207T052204Z.dump  -> window is 00:22 EST to now, ~10.5h
```

For an exact window, run `hc admin backup --db` now and run the query below
when the window ends.

## Run the query

Set `SSH` to the `ssh` command that `hc admin db --entrypoint` prints for
the database node.
The dump's `BillingUsage` rows are loaded into a temporary table
`old_usage`, which disappears when the session ends; the live tables are only
read.

```sh
DUMP=~/backend-db_20261207T052204Z.dump
SSH="ssh -i <key> <user>@<db node ip>"
CONTAINER='$(sudo docker ps -q --filter label=com.docker.compose.service=postgres)'
PG="sudo docker exec -i $CONTAINER"

{
  echo 'CREATE TEMP TABLE old_usage (LIKE public."BillingUsage");'
  $SSH "$PG pg_restore -a -t BillingUsage -f -" < "$DUMP" \
    | sed 's/^COPY public."BillingUsage"/COPY old_usage/'
  cat <<'SQL'
WITH totals AS (
  SELECT u.uid,
         coalesce(sum(t.n), 0) AS now_tokens,
         coalesce(sum(o.n), 0) AS old_tokens
  FROM public."BillingUsage" u
  LEFT JOIN LATERAL (
    SELECT sum(v.value::bigint) AS n
    FROM jsonb_each(u.used_quota__model_tokens) m,
         jsonb_each_text(m.value) v
  ) t ON true
  LEFT JOIN old_usage ou ON ou.id = u.id
  LEFT JOIN LATERAL (
    SELECT sum(v.value::bigint) AS n
    FROM jsonb_each(ou.used_quota__model_tokens) m,
         jsonb_each_text(m.value) v
  ) o ON true
  GROUP BY u.uid
)
SELECT totals.uid, e.email, now_tokens - old_tokens AS tokens
FROM totals
LEFT JOIN public."AuthEmail" e ON e.uid = totals.uid
WHERE now_tokens > old_tokens
ORDER BY tokens DESC
LIMIT 20;
SQL
} | $SSH "$PG sh -c 'psql -v ON_ERROR_STOP=1 -U \$POSTGRES_USER -d \$POSTGRES_DB'"
```

Output:

```
 uid |        email        |  tokens
-----+---------------------+-----------
   7 | someone@example.com | 100000000
   9 | other@example.com   |  90000000
```

`tokens` adds input, cache read, cache write, and output tokens of every
model. A billing period that started after the dump has no `old_usage` row,
so all its tokens count toward the window.
