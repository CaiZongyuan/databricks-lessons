import { DuckDBInstance } from '@duckdb/node-api';
import { mkdtemp, rm, stat, writeFile } from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir, cpus, totalmem, platform, arch } from 'node:os';
import { join } from 'node:path';
import { performance } from 'node:perf_hooks';
import assert from 'node:assert/strict';
import { paths, exists, DATA_URL } from '../src/workspace.ts';
import { sqlLiteral as q } from '../src/protocol.ts';
const w=paths(process.argv[2]||'workspaces/nyc-taxi');
if(!(await exists(w.raw)))throw Error('Download official source first');
const dir=await mkdtemp(join(tmpdir(),'ods-bench-'));
const instance=await DuckDBInstance.create(':memory:');
const con=await instance.connect();
try{
  const threads=Number(process.env.ODS_THREADS||'4'), reps=Number(process.env.ODS_REPS||'7');
  if(!Number.isInteger(threads)||threads<1||threads>128||!Number.isInteger(reps)||reps<3||reps>100)throw Error('Invalid threads/reps');
  await con.run(`SET threads=${threads}`);await con.run("SET memory_limit='1GB'");await con.run(`SET temp_directory=${q(dir)}`);
  await con.run('INSTALL ducklake');await con.run('LOAD ducklake');
  const csv=join(dir,'trips.csv');
  const parquet=`read_parquet(${q(w.raw)})`;
  const types="{'tpep_pickup_datetime':'TIMESTAMP','PULocationID':'INTEGER','total_amount':'DECIMAL(18,2)','trip_distance':'DOUBLE'}";
  // All backends use the same four logical columns; CSV generated from the genuine source.
  const projection='tpep_pickup_datetime, PULocationID, CAST(total_amount AS DECIMAL(18,2)) AS total_amount, trip_distance';
  await con.run(`COPY (SELECT ${projection} FROM ${parquet}) TO ${q(csv)} (FORMAT CSV, HEADER true)`);
  const csvTable=`read_csv(${q(csv)}, auto_detect=false, header=true, columns=${types})`;
  await con.run(`ATTACH ${q('ducklake:'+join(dir,'bench.ducklake'))} AS lake (DATA_PATH ${q(join(dir,'data').replaceAll('\\','/')+'/')})`);
  const setupStart=performance.now();await con.run(`CREATE TABLE lake.main.trips AS SELECT ${projection} FROM ${parquet}`);const ingestMs=performance.now()-setupStart;
  const engines={csv:csvTable,parquet,lakehouse:'lake.main.trips'};
  const workloads={aggregate:(t:string)=>`SELECT PULocationID, count(*) AS n, sum(CAST(total_amount AS DECIMAL(18,2))) AS amount FROM ${t} GROUP BY PULocationID ORDER BY PULocationID NULLS LAST`,selective:(t:string)=>`SELECT PULocationID, count(*) AS n, sum(CAST(total_amount AS DECIMAL(18,2))) AS amount FROM ${t} WHERE tpep_pickup_datetime >= TIMESTAMP '2024-01-15' AND tpep_pickup_datetime < TIMESTAMP '2024-01-16' AND trip_distance>5 GROUP BY PULocationID ORDER BY PULocationID NULLS LAST`};
  const results=[];
  const read=async(sql:string)=>(await con.runAndReadAll(sql)).getRowsJson();
  for(const [name,make] of Object.entries(workloads)){
    const expected=await read(make(parquet));
    const names=Object.keys(engines) as (keyof typeof engines)[];
    const times=Object.fromEntries(names.map(k=>[k,[] as number[]])) as Record<keyof typeof engines,number[]>;
    for(const k of names)assert.deepEqual(await read(make(engines[k])),expected); // untimed warmup and correctness
    for(let i=0;i<reps;i++)for(let j=0;j<names.length;j++){
      const k=names[(i+j)%names.length],start=performance.now();const actual=await read(make(engines[k]));times[k].push(performance.now()-start);assert.deepEqual(actual,expected);
    }
    for(const k of names){const a=[...times[k]].sort((a,b)=>a-b);const mid=Math.floor(a.length/2);results.push({workload:name,engine:k,medianMs:a.length%2?a[mid]:(a[mid-1]+a[mid])/2,p95Ms:a[Math.ceil(a.length*.95)-1],runsMs:times[k],resultRows:expected.length});}
  }
  const hash=createHash('sha256');for await(const chunk of createReadStream(w.raw))hash.update(chunk);
  const report={dataset:{url:DATA_URL,sha256:hash.digest('hex'),rows:(await read(`SELECT count(*) FROM ${parquet}`))[0][0],parquetBytes:(await stat(w.raw)).size,csvFourColumnsBytes:(await stat(csv)).size},environment:{duckdb:(await read('SELECT version()'))[0][0],node:process.version,platform:platform(),arch:arch(),cpu:cpus()[0]?.model,logicalCores:cpus().length,ramBytes:totalmem(),threads,memoryLimit:'1GB',reps,cache:'warm; not cold-cache'},ingestMs,processRssAfterBytes:process.memoryUsage.rss(),results};
  await writeFile('benchmark-results.json',JSON.stringify(report,null,2)+'\n');console.table(results.map(({runsMs,...r})=>r));console.log('Saved benchmark-results.json');
}finally{con.disconnectSync();instance.closeSync();await rm(dir,{recursive:true,force:true});}
