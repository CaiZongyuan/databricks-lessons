-- Run individual statements in the SQL preview, or use a standalone DuckDB CLI.
SELECT count(*) AS records FROM raw_trips;
SELECT PULocationID, count(*) AS trips, round(avg(total_amount),2) AS avg_amount
FROM lake.main.trips
WHERE tpep_pickup_datetime >= TIMESTAMP '2024-01-01'
  AND tpep_pickup_datetime < TIMESTAMP '2024-02-01'
GROUP BY PULocationID ORDER BY trips DESC LIMIT 20;
SELECT * FROM lake.snapshots() ORDER BY snapshot_id DESC;
-- Replace 1 with a snapshot id at which trips already existed.
SELECT * FROM lake.main.trips AT (VERSION => 1) LIMIT 20;
