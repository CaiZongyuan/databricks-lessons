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

-- v0.2: inspect provenance without assuming all trips belong to filename month.
SELECT _ods_file_key, COUNT(*) AS rows FROM lake.bronze.yellow_trips GROUP BY 1 ORDER BY 1;
-- CSV lookup is stored as text; explicit cast makes join contract visible.
SELECT z.Zone, count(*) AS trips, avg(t.total_amount) AS avg_total_amount
FROM lake.bronze.yellow_trips t JOIN lake.reference.taxi_zones z
ON t.PULocationID=TRY_CAST(z.LocationID AS BIGINT)
WHERE z.Borough='Manhattan' AND t.tpep_pickup_datetime >= TIMESTAMP '2024-01-01'
AND t.tpep_pickup_datetime < TIMESTAMP '2024-04-01'
GROUP BY 1 ORDER BY trips DESC;
