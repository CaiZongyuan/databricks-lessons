import { performance } from 'node:perf_hooks';
import { join } from 'node:path';
import { mkdir, writeFile, rename, rm } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import type { Workspace } from './workspace.ts';
import { LocalFileConnector, loadSources, parseSourceId, readRelation, rawDir } from './connectors.ts';
import type { Candidate, Source } from './connectors.ts';
import { assertSourceSchema, decideFile, managedAsset, evaluateAccess } from './catalog.ts';
import type { Asset, Column, Grant } from './catalog.ts';
import { sqlLiteral as q } from './protocol.ts';
// Runs only inside Lakehouse's serial queue. One owner process; no other writers.
export interface Session {run(sql:string):Promise<unknown>;rows(sql:string):Promise<unknown[][]>}
const ledger='lake.ods_system.ingested_files';
export async function bootstrap(s:Session){
 await s.run('CREATE SCHEMA IF NOT EXISTS lake.ods_system');await s.run('CREATE SCHEMA IF NOT EXISTS lake.bronze');await s.run('CREATE SCHEMA IF NOT EXISTS lake.reference');
 await s.run(`CREATE TABLE IF NOT EXISTS ${ledger} (source_id VARCHAR, file_key VARCHAR, sha256 VARCHAR, bytes BIGINT, row_count BIGINT, schema_json VARCHAR, origin VARCHAR, loaded_at TIMESTAMP)`);
}
export async function catalog(s:Session,w:Workspace){
 const sources=await loadSources(w), connector=new LocalFileConnector(w);const assets:Asset[]=[];
 const tableRows=await s.rows("SELECT table_schema, table_name FROM information_schema.tables WHERE table_catalog='lake' AND table_schema <> 'ods_system' ORDER BY table_schema,table_name");
 for(const src of sources){const [,schema,table]=src.target.split('.');const actual=tableRows.some(r=>r[0]===schema&&r[1]===table);let columns:Column[]|undefined;if(actual)columns=(await s.rows(`DESCRIBE SELECT * FROM ${src.target}`)).map(r=>({name:String(r[0]),type:String(r[1])}));assets.push(managedAsset(src,columns));for(const c of await connector.discover(src))assets.push({name:`lake.external.${c.key.replace(/[^a-zA-Z0-9_]/g,'_')}`,kind:'external_file',owner:src.owner,description:src.description,state:'available',sourceId:src.id,location:'data/raw/'+c.key});}
 for(const r of tableRows){const name=`lake.${r[0]}.${r[1]}`;if(!assets.some(a=>a.name===name))assets.push({name,kind:'managed_table',owner:'local-owner',description:'Existing DuckLake table (including v0.1 assets)',state:'available'});}
 assets.push({name:'lake.raw.files',kind:'volume',owner:'local-owner',description:'Local raw file directory (logical volume, not a UC volume)',state:'available',location:'data/raw/'});
 return {sources,assets};
}
export async function checkpoint(s:Session){return (await s.rows(`SELECT source_id,file_key,sha256,CAST(bytes AS VARCHAR),CAST(row_count AS VARCHAR),origin,CAST(loaded_at AS VARCHAR) FROM ${ledger} ORDER BY source_id,file_key`)).map(r=>({sourceId:r[0],key:r[1],sha256:r[2],bytes:r[3],rows:r[4],origin:r[5],loadedAt:r[6]}));}
export async function sourceSummary(s:Session,w:Workspace){const sources=await loadSources(w);const c=new LocalFileConnector(w);const history=await checkpoint(s);return Promise.all(sources.map(async src=>({...src,files:(await c.discover(src)).map(f=>({key:f.key,bytes:f.bytes,previouslyCommitted:history.some(h=>h.sourceId===src.id&&h.key===f.key)})),committed:history.filter(h=>h.sourceId===src.id).length})));}
export async function previewAsset(s:Session,w:Workspace,name:unknown){if(typeof name!=='string')throw Error('Expected asset name');const a=(await catalog(s,w)).assets.find(x=>x.name===name);if(!a||a.state!=='available')throw Error('Asset not available');let rel:string;if(a.kind==='managed_table'){rel=a.name.split('.').map(i=>'"'+i.replaceAll('"','""')+'"').join('.');}else if(a.kind==='external_file'){const src=(await loadSources(w)).find(x=>x.id===a.sourceId)!;const candidate=(await new LocalFileConnector(w).discover(src)).find(x=>'data/raw/'+x.key===a.location);if(!candidate)throw Error('File disappeared');rel=readRelation(candidate.format,candidate.path);}else throw Error('Preview supports tables and external files');return {asset:a,columns:(await s.rows(`DESCRIBE SELECT * FROM ${rel}`)).map(r=>({name:r[0],type:r[1]})),rows:await s.rows(`SELECT * FROM ${rel} LIMIT 20`)};}
export type FileResult={key:string;status:'loaded'|'skipped'|'failed';sha256?:string;rows?:string;bytes?:number;error?:string;elapsedMs:number};
async function loadOne(s:Session,w:Workspace,src:Source,candidate:Candidate,failAfterInsert=false):Promise<FileResult>{
 const start=performance.now();let staged;let transaction=false;let committed=false;
 try{
  staged=await new LocalFileConnector(w).stage(candidate);
  // Recheck inside the owning process and keep data + ledger in one catalog transaction.
  const prev=await s.rows(`SELECT file_key,sha256,schema_json,CAST(row_count AS VARCHAR) FROM ${ledger} WHERE source_id=${q(src.id)}`);
  const decision=decideFile(candidate.key,staged.sha256,prev.map(r=>({key:String(r[0]),sha256:String(r[1])})));
  if(decision==='skip')return {key:candidate.key,status:'skipped',sha256:staged.sha256,rows:String(prev.find(r=>r[0]===candidate.key)![3]),bytes:staged.bytes,elapsedMs:performance.now()-start};
  if(decision!=='load')throw Error(decision==='conflict'?'Previously committed logical file has changed; manual reconciliation required':'Identical content under a different logical file key');
  const relation=readRelation(candidate.format,staged.path);
  const schema=assertSourceSchema(src.id,await s.rows(`DESCRIBE SELECT * FROM ${relation}`));
  if(prev.length&&prev.some(r=>r[2]!==schema))throw Error('Schema drift; no data committed. Review schema before migration.');
  const n=String((await s.rows(`SELECT CAST(count(*) AS VARCHAR) FROM ${relation}`))[0][0]);if(!/^\d+$/.test(n))throw Error('Invalid row count');
  const projection=`SELECT *, ${q(src.id)} AS _ods_source_id, ${q(candidate.key)} AS _ods_file_key, ${q(staged.sha256)} AS _ods_sha256 FROM ${relation}`;
  await s.run('BEGIN TRANSACTION');transaction=true;
  await s.run(`CREATE TABLE IF NOT EXISTS ${src.target} AS ${projection} LIMIT 0`);
  await s.run(`INSERT INTO ${src.target} BY NAME ${projection}`);
  if(failAfterInsert)throw Error('Injected failure after INSERT, before ledger');
  await s.run(`INSERT INTO ${ledger} VALUES (${q(src.id)},${q(candidate.key)},${q(staged.sha256)},${staged.bytes},${n},${q(schema)},${q(candidate.origin)},current_timestamp)`);
  await s.run('COMMIT');transaction=false;committed=true;
  return {key:candidate.key,status:'loaded',sha256:staged.sha256,rows:n,bytes:staged.bytes,elapsedMs:performance.now()-start};
 }catch(e){if(transaction){try{await s.run('ROLLBACK');}catch(rollback){throw Error('Transaction state uncertain; restart the owning service and inspect ledger. '+String(rollback));}}return {key:candidate.key,status:'failed',error:String(e instanceof Error?e.message:e),elapsedMs:performance.now()-start};}
 finally{if(staged)try{await staged.cleanup();}catch(e){console.error('Staging cleanup warning; committed='+committed,String(e));}}
}
export async function sync(s:Session,w:Workspace,input:unknown,options:{failAfterInsert?:boolean}={}){
 const id=parseSourceId(input);const src=(await loadSources(w)).find(x=>x.id===id)!;if(!src.enabled)throw Error('Source disabled');const runId=randomUUID(),start=performance.now();const files=await new LocalFileConnector(w).discover(src);const results:FileResult[]=[];
 for(const f of files)results.push(await loadOne(s,w,src,f,options.failAfterInsert));
 const report={runId,sourceId:id,finishedAt:new Date().toISOString(),elapsedMs:performance.now()-start,discovered:files.length,loaded:results.filter(r=>r.status==='loaded').length,skipped:results.filter(r=>r.status==='skipped').length,failed:results.filter(r=>r.status==='failed').length,files:results};
 // Informational log only. Committed ledger is authoritative after crashes.
 const dir=join(w.root,'runs');const path=join(dir,runId+'.json'),tmp=path+'.tmp';try{await mkdir(dir,{recursive:true});await writeFile(tmp,JSON.stringify(report,null,2)+'\n',{flag:'wx'});await rename(tmp,path);return {...report,logSaved:true};}catch(e){await rm(tmp,{force:true}).catch(()=>undefined);return {...report,logSaved:false,logError:String(e)};}
}
export function policyDemo(){const asset:Asset={name:'lake.bronze.yellow_trips',kind:'managed_table',owner:'local-owner',description:'Example',state:'available'};const grants:Grant[]=[{principal:'analyst',resource:'lake',privilege:'USE_CATALOG'},{principal:'analyst',resource:'lake.bronze',privilege:'USE_SCHEMA'},{principal:'analyst',resource:asset.name,privilege:'SELECT'}];return {mode:'educational only; not enforced on trusted SQL',asset,grants,read:evaluateAccess('analyst',asset,'SELECT',grants),write:evaluateAccess('analyst',asset,'MODIFY',grants)};}
