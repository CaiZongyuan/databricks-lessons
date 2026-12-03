import { createHash, randomUUID } from 'node:crypto';
import { createReadStream, createWriteStream } from 'node:fs';
import { readdir, mkdir, stat, lstat, rm, open, link, readFile, writeFile, mkdtemp, copyFile } from 'node:fs/promises';
import { join, dirname } from 'node:path';
import { pipeline } from 'node:stream/promises';
import { Readable } from 'node:stream';
import type { Workspace } from './workspace.ts';
import { sqlLiteral as q } from './protocol.ts';

const ROOT='https://d37ci6vzurychx.cloudfront.net/';
export type SourceId='nyc-yellow'|'nyc-zones';
export type Format='parquet'|'csv';
export type Source = {id:SourceId; format:Format; target:string; description:string; owner:string; enabled:boolean};
const defaults:Source[]=[
 {id:'nyc-yellow',format:'parquet',target:'lake.bronze.yellow_trips',description:'Official NYC TLC monthly Yellow Taxi Trip Records; raw, uncleaned.',owner:'local-owner',enabled:true},
 {id:'nyc-zones',format:'csv',target:'lake.reference.taxi_zones',description:'Official TLC taxi zone lookup; CSV fields preserved as strings.',owner:'local-owner',enabled:true}
];
export const sourceIds=defaults.map(s=>s.id);
export function parseSourceId(x:unknown):SourceId { if(x!=='nyc-yellow'&&x!=='nyc-zones')throw Error('Unknown source');return x; }
export function sourceFilename(id:SourceId,name:string){return id==='nyc-yellow'?/^yellow_tripdata_20\d{2}-(0[1-9]|1[0-2])\.parquet$/.test(name):name==='taxi_zone_lookup.csv';}
export function monthFilename(month:string){if(!/^20\d{2}-(0[1-9]|1[0-2])$/.test(month))throw Error('Expected YYYY-MM (2000-2099)');return `yellow_tripdata_${month}.parquet`;}
export function sourceUrl(id:SourceId,file:string){if(!sourceFilename(id,file))throw Error('Invalid source filename');return ROOT+(id==='nyc-yellow'?'trip-data/':'misc/')+file;}
export function rawDir(w:Workspace){return dirname(w.raw);}
export async function loadSources(w:Workspace):Promise<Source[]> {
 const path=join(w.root,'sources.json');
 const template={formatVersion:1,sources:defaults.map(({id,description,owner,enabled})=>({id,description,owner,enabled}))};
 try{await writeFile(path,JSON.stringify(template,null,2)+'\n',{flag:'wx'});}catch(e){if((e as NodeJS.ErrnoException).code!=='EEXIST')throw e;}
 const m=JSON.parse(await readFile(path,'utf8'));
 if(m.formatVersion!==1||!Array.isArray(m.sources)||m.sources.length!==defaults.length)throw Error('Invalid sources.json');
 return defaults.map(d=>{const matches=m.sources.filter((s:any)=>s?.id===d.id);const a=matches[0];if(matches.length!==1||typeof a.description!=='string'||typeof a.owner!=='string'||typeof a.enabled!=='boolean')throw Error('Invalid source configuration: '+d.id);return {...d,description:a.description,owner:a.owner,enabled:a.enabled};});
}
export type Candidate={key:string;path:string;format:Format;bytes:number;origin:string};
export type Staged={path:string;sha256:string;bytes:number;cleanup:()=>Promise<void>};
export interface Connector {discover(source:Source):Promise<Candidate[]>;stage(candidate:Candidate):Promise<Staged>}
export async function sha256(path:string){const h=createHash('sha256');for await(const b of createReadStream(path))h.update(b);return h.digest('hex');}
export class LocalFileConnector implements Connector {
 readonly w:Workspace;
 constructor(w:Workspace){this.w=w;}
 async discover(source:Source){const entries=await readdir(rawDir(this.w),{withFileTypes:true});const results:Candidate[]=[];for(const e of entries){if(!e.isFile()||!sourceFilename(source.id,e.name))continue;const path=join(rawDir(this.w),e.name);results.push({key:e.name,path,format:source.format,bytes:(await stat(path)).size,origin:sourceUrl(source.id,e.name)});}return results.sort((a,b)=>a.key.localeCompare(b.key));}
 async stage(c:Candidate):Promise<Staged>{
  // Publishers must use atomic rename and must not modify published files in place.
  // A private staged copy ensures the bytes hashed are the bytes read by the engine.
  const dir=await mkdtemp(join(this.w.temp,'ingest-'));const path=join(dir,c.key);
  try{const s=await lstat(c.path);if(!s.isFile()||s.isSymbolicLink())throw Error('Expected regular file');await copyFile(c.path,path);await validateFile(path,c.format);return {path,sha256:await sha256(path),bytes:(await stat(path)).size,cleanup:()=>rm(dir,{recursive:true,force:true})};}
  catch(e){await rm(dir,{recursive:true,force:true});throw e;}
 }
}
export async function validateFile(path:string,format:Format){const fd=await open(path,'r');try{const s=await fd.stat();if(s.size===0)throw Error('Empty file');if(format==='parquet'){if(s.size<12)throw Error('Invalid Parquet');const a=Buffer.alloc(4),b=Buffer.alloc(4);await fd.read(a,0,4,0);await fd.read(b,0,4,s.size-4);if(a.toString()!=='PAR1'||b.toString()!=='PAR1')throw Error('Invalid Parquet magic bytes');}}finally{await fd.close();}}
export function readRelation(format:Format,path:string){return format==='parquet'?`read_parquet(${q(path)})`:`read_csv_auto(${q(path)}, header=true, all_varchar=true)`;}
export async function downloadOfficial(w:Workspace,id:SourceId,file:string){const url=sourceUrl(id,file);const format=id==='nyc-yellow'?'parquet':'csv';const dest=join(rawDir(w),file);await mkdir(rawDir(w),{recursive:true});const tmp=dest+'.'+randomUUID()+'.tmp';let downloaded=false;
 try{try{await lstat(dest);}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;const r=await fetch(url,{signal:AbortSignal.timeout(300000),redirect:'error'});if(!r.ok||!r.body)throw Error('Download failed: '+r.status);await pipeline(Readable.fromWeb(r.body as any),createWriteStream(tmp,{flags:'wx'}));await validateFile(tmp,format);try{await link(tmp,dest);downloaded=true;}catch(e){if((e as NodeJS.ErrnoException).code!=='EEXIST')throw e;}}const s=await lstat(dest);if(!s.isFile()||s.isSymbolicLink())throw Error('Expected regular local file');await validateFile(dest,format);return {file:dest,url,downloaded,bytes:s.size,sha256:await sha256(dest)};}finally{await rm(tmp,{force:true});}
}
