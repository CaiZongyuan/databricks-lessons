import { test } from 'node:test';
import assert from 'node:assert/strict';
import { init, exists } from '../src/workspace.ts';
import { Lakehouse } from '../src/lake.ts';
test('official NYC data and lakehouse result equivalence (uses local workspace; stop server first)',async()=>{const w=await init(process.env.ODS_WORKSPACE||'workspaces/nyc-taxi');assert.ok(await exists(w.raw),'Run npm run cli -- download first');const db=await Lakehouse.open(w);try{const a=await db.importTaxi();assert.ok(Number(a.rows)>0);assert.equal((await db.importTaxi()).alreadyExists,true);const query=(table:string)=>`SELECT count(*) AS n, round(sum(CAST(total_amount AS DECIMAL(18,2))),2) AS total FROM ${table}`;const raw=await db.query(query('raw_trips'));const lake=await db.query(query('lake.main.trips'));assert.deepEqual(raw.rows,lake.rows);}finally{await db.close();}});
