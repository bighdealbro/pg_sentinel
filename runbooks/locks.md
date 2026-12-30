# PostgreSQL Lock & Blocking Query Runbook

## Symptoms

- Queries hanging indefinitely or timing out.
- `pg_stat_activity` shows `wait_event_type = 'Lock'` or `cardinality(pg_blocking_pids(pid)) > 0`.

## Diagnostic Queries

```sql
SELECT blocked.pid AS blocked_pid,
       pg_blocking_pids(blocked.pid) AS blocking_pids,
       blocked.query AS blocked_query,
       blocking.query AS blocking_query,
       blocked.state
FROM pg_stat_activity blocked
JOIN pg_stat_activity blocking ON blocking.pid = ANY(pg_blocking_pids(blocked.pid))
WHERE cardinality(pg_blocking_pids(blocked.pid)) > 0;
```
