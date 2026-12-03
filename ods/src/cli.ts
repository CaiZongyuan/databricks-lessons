import { downloadOfficial, monthFilename, loadSources } from './connectors.ts';
import { init, DATA_URL, exists } from './workspace.ts';
import { createWriteStream } from 'node:fs';
import { rename, rm, open } from 'node:fs/promises';
import { pipeline } from 'node:stream/promises';
import { Readable } from 'node:stream';
import { createHash } from 'node:crypto';
import { createReadStream } from 'node:fs';
const [cmd,arg,...rest]=process.argv.slice(2);
const base=process.env.ODS_URL || 'http://127.0.0.1:4310';
async function request(path:string,body?:unknown){const r=await fetch(base+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await r.json();if(!r.ok)throw new Error(data.error||r.statusText);return data;}
async function sha(file:string){const h=createHash('sha256');for await(const chunk of createReadStream(file))h.update(chunk);return h.digest('hex');}
async function parquetCheck(file:string){const fd=await open(file,'r');try{const s=await fd.stat();if(s.size<12)throw Error('Invalid parquet file');const a=Buffer.alloc(4),b=Buffer.alloc(4);await fd.read(a,0,4,0);await fd.read(b,0,4,s.size-4);if(a.toString()!=='PAR1'||b.toString()!=='PAR1')throw Error('Invalid parquet magic bytes');}finally{await fd.close();}}
try {
  if(cmd==='init'){console.log(await init(arg||'workspaces/nyc-taxi'));}
  else if(cmd==='download'){
    const w=await init(arg||'workspaces/nyc-taxi');
    if(!(await exists(w.raw))){const tmp=w.raw+'.'+process.pid+'.tmp';try{const r=await fetch(DATA_URL,{signal:AbortSignal.timeout(300000)});if(!r.ok||!r.body)throw Error('Download failed: '+r.status);await pipeline(Readable.fromWeb(r.body as any),createWriteStream(tmp,{flags:'wx'}));await parquetCheck(tmp);await rename(tmp,w.raw);}finally{await rm(tmp,{force:true});}}
    await parquetCheck(w.raw);console.log(JSON.stringify({file:w.raw,sha256:await sha(w.raw),url:DATA_URL},null,2));
  } else if(cmd==='fetch-months'){
    const w=await init(process.env.ODS_WORKSPACE||'workspaces/nyc-taxi');await loadSources(w);
    const months=[arg,...rest].filter(Boolean);if(!months.length)throw Error('Provide one or more YYYY-MM months');
    for(const month of months)console.log(JSON.stringify(await downloadOfficial(w,'nyc-yellow',monthFilename(month)),null,2));
  } else if(cmd==='fetch-zones'){
    const w=await init(process.env.ODS_WORKSPACE||'workspaces/nyc-taxi');await loadSources(w);console.log(JSON.stringify(await downloadOfficial(w,'nyc-zones','taxi_zone_lookup.csv'),null,2));
  } else if(cmd==='sync'){const result=await request('/api/sync',{sourceId:arg});console.log(JSON.stringify(result,null,2));if(result.failed)process.exitCode=1;}
  else if(cmd==='catalog'||cmd==='sources'||cmd==='checkpoint'||cmd==='policy-demo'){console.log(JSON.stringify(await request('/api/'+cmd),null,2));}
  else if(cmd==='asset'){console.log(JSON.stringify(await request('/api/asset?name='+encodeURIComponent(arg)),null,2));}
  else if(cmd==='query'){console.log(JSON.stringify(await request('/api/query',{sql:[arg,...rest].join(' ')}),null,2));}
  else if(cmd==='import'||cmd==='demo'){console.log(JSON.stringify(await request('/api/'+cmd,{}),null,2));}
  else if(cmd==='status'||cmd==='snapshots'){console.log(JSON.stringify(await request('/api/'+cmd),null,2));}
  else if(cmd==='history'){console.log(JSON.stringify(await request('/api/history/'+encodeURIComponent(arg)),null,2));}
  else {console.log('Commands: init [workspace], download [workspace], status, import, query <sql>, snapshots, history <id>, demo, fetch-months <YYYY-MM ...>, fetch-zones, sources, catalog, sync <nyc-yellow|nyc-zones>, checkpoint, asset <name>, policy-demo');process.exitCode=1;}
}catch(e){console.error(e);process.exitCode=1;}
