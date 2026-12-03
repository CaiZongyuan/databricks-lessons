import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { init } from '../src/workspace.ts';
import { Lakehouse } from '../src/lake.ts';
test('DuckLake transaction, history, rollback and reopen',async()=>{const dir=await mkdtemp(join(tmpdir(),'ods-lake-'));let db:Lakehouse|undefined;try{const w=await init(dir);db=await Lakehouse.open(w);const result=await db.demo();assert.equal(Number(result.old[0][1]),10);assert.equal(Number(result.current[0][1]),25);assert.equal(Number(result.afterRollback[0][1]),25);assert.ok(BigInt(String(result.after))>BigInt(String(result.before)));const r=await db.query('SELECT * FROM range(1000)',10);assert.equal(r.rows.length,10);assert.equal(r.truncated,true);await db.close();db=undefined;db=await Lakehouse.open(w);const saved=await db.query('SELECT amount FROM lake.main.lesson1_demo');assert.equal(Number(saved.rows[0][0]),25);}finally{if(db)await db.close();await rm(dir,{recursive:true,force:true});}});
