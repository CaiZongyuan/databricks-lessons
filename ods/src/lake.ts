import { DuckDBInstance } from '@duckdb/node-api';
import type { DuckDBConnection } from '@duckdb/node-api';
import { exists } from './workspace.ts';
import type { Workspace } from './workspace.ts';
import { sqlLiteral as q, selectSql, snapshotId, SerialQueue } from './protocol.ts';
import { performance } from 'node:perf_hooks';
import * as ingestion from './ingestion.ts';
import type { Session } from './ingestion.ts';

export class Lakehouse {
  private queue = new SerialQueue();
  readonly workspace: Workspace;
  private readonly conn: DuckDBConnection;
  private readonly instance: DuckDBInstance;
  private constructor(workspace: Workspace, conn: DuckDBConnection, instance: DuckDBInstance) {
    this.workspace=workspace; this.conn=conn; this.instance=instance;
  }
  static async open(w:Workspace):Promise<Lakehouse> {
    const instance=await DuckDBInstance.create(':memory:');
    const conn=await instance.connect();
    try {
      await conn.run(`SET threads=4`);
      await conn.run(`SET memory_limit='1GB'`);
      await conn.run(`SET temp_directory=${q(w.temp)}`);
      await conn.run(`INSTALL ducklake`);
      await conn.run(`LOAD ducklake`);
      // Native DuckDB metadata catalog, single owning process. DuckLake chooses
      // the default sibling data path only if DATA_PATH is omitted.
      const path=w.lake.replaceAll('\\','/')+'/';
      await conn.run(`ATTACH ${q('ducklake:'+w.catalog.replaceAll('\\','/'))} AS lake (DATA_PATH ${q(path)})`);
      if (await exists(w.raw)) await conn.run(`CREATE TEMP VIEW raw_trips AS SELECT * FROM read_parquet(${q(w.raw)})`);
      const lake=new Lakehouse(w,conn,instance);
      await ingestion.bootstrap(lake.session());
      return lake;
    } catch(e) { conn.disconnectSync(); instance.closeSync(); throw e; }
  }
  private async read(sql:string) {
    const t=performance.now();
    const r=await this.conn.runAndReadAll(sql);
    return {columns:r.columnNames(),rows:r.getRowsJson(),elapsedMs:performance.now()-t};
  }
  private session():Session { return {run:sql=>this.conn.run(sql),rows:async sql=>(await this.read(sql)).rows}; }
  catalog(){return this.queue.run(()=>ingestion.catalog(this.session(),this.workspace));}
  sources(){return this.queue.run(()=>ingestion.sourceSummary(this.session(),this.workspace));}
  checkpoint(){return this.queue.run(()=>ingestion.checkpoint(this.session()));}
  asset(name:unknown){return this.queue.run(()=>ingestion.previewAsset(this.session(),this.workspace,name));}
  sync(id:unknown, options:{failAfterInsert?:boolean}={}){return this.queue.run(()=>ingestion.sync(this.session(),this.workspace,id,options));}
  async query(sql:unknown,limit=500) {
    const bounded=selectSql(sql,limit);
    return this.queue.run(async()=>{const r=await this.read(bounded); return {...r,rows:r.rows.slice(0,limit),truncated:r.rows.length>limit};});
  }
  async status() {
    return this.queue.run(async()=>({name:'NYC Taxi',rawExists:await exists(this.workspace.raw),version:(await this.read('SELECT version() AS version')).rows[0],tables:(await this.read("SELECT table_schema,table_name FROM information_schema.tables WHERE table_catalog='lake' ORDER BY table_name")).rows}));
  }
  async importTaxi() {
    return this.queue.run(async()=>{
      if (!(await exists(this.workspace.raw))) throw new Error('Download the official NYC file first (npm run cli -- download <workspace>), then restart server if needed');
      await this.conn.run(`CREATE TEMP VIEW IF NOT EXISTS raw_trips AS SELECT * FROM read_parquet(${q(this.workspace.raw)})`);
      const existing=await this.read("SELECT count(*) FROM information_schema.tables WHERE table_catalog='lake' AND table_schema='main' AND table_name='trips'");
      const already=Number(existing.rows[0][0])>0;
      if (!already) await this.conn.run('CREATE TABLE lake.main.trips AS SELECT * FROM raw_trips');
      const counts=await this.read('SELECT count(*) FROM lake.main.trips');
      return {alreadyExists:already,rows:counts.rows[0][0]};
    });
  }
  async snapshots() { return this.queue.run(()=>this.read('SELECT snapshot_id, snapshot_time, schema_version FROM lake.snapshots() ORDER BY snapshot_id DESC LIMIT 100')); }
  async history(version:unknown) {return this.query(`SELECT * FROM lake.main.trips AT (VERSION => ${snapshotId(version)})`,100);}
  async demo() {
    return this.queue.run(async()=>{
      // Reserved demo table; recreate to make each run deterministic. No taxi data modified.
      await this.conn.run('DROP TABLE IF EXISTS lake.main.lesson1_demo');
      await this.conn.run('CREATE TABLE lake.main.lesson1_demo AS SELECT 1 AS id, 10 AS amount');
      const before=(await this.read('SELECT id FROM lake.current_snapshot()')).rows[0][0];
      await this.conn.run('BEGIN TRANSACTION');
      try { await this.conn.run('UPDATE lake.main.lesson1_demo SET amount=25 WHERE id=1'); await this.conn.run('COMMIT'); }
      catch(e) { await this.conn.run('ROLLBACK').catch(()=>undefined); throw e; }
      const after=(await this.read('SELECT id FROM lake.current_snapshot()')).rows[0][0];
      const old=await this.read(`SELECT * FROM lake.main.lesson1_demo AT (VERSION => ${snapshotId(before)})`);
      const current=await this.read('SELECT * FROM lake.main.lesson1_demo');
      // Rollback check: never publish an uncommitted change.
      await this.conn.run('BEGIN TRANSACTION');
      try { await this.conn.run('UPDATE lake.main.lesson1_demo SET amount=999'); }
      finally { await this.conn.run('ROLLBACK'); }
      const rollback=await this.read('SELECT * FROM lake.main.lesson1_demo');
      return {before,after,old:old.rows,current:current.rows,afterRollback:rollback.rows};
    });
  }
  close() { return this.queue.run(async()=>{this.conn.disconnectSync(); this.instance.closeSync();}); }
}
