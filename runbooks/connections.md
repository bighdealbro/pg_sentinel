# PostgreSQL Connection Pool Exhaustion Runbook

## Symptoms

- Application throws `FATAL: sorry, too many clients already`.
- `used_connections` is close to `max_connections` (e.g., > 85%).

## Diagnostic Queries

```sql
SELECT state, usename, application_name, count(*)
FROM pg_stat_activity
GROUP BY state, usename, application_name
ORDER BY count(*) DESC;
```
