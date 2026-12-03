import { Hono } from 'hono';
import { serve } from '@hono/node-server';
import { readFile } from 'node:fs/promises';
import { init } from './workspace.ts';
import { Lakehouse } from './lake.ts';
import { policyDemo } from './ingestion.ts';
const port=Number(process.env.PORT || '4310');
if (!Number.isInteger(port)||port<1024||port>65535) throw Error('Invalid PORT');
const lake=await Lakehouse.open(await init(process.argv[2]||'workspaces/nyc-taxi'));
const html=await readFile(new URL('../web/index.html',import.meta.url),'utf8');
const app=new Hono();
// Trusted single-user localhost only, not production security. Reject unexpected
// hosts and cross-origin browser requests; SQL itself is NOT a security boundary.
const allowed=new Set([`127.0.0.1:${port}`,`localhost:${port}`]);
app.use('*',async(c,next)=>{
  if (!allowed.has(c.req.header('host')||'')) return c.json({error:'Forbidden host'},403);
  const origin=c.req.header('origin');
  if (origin && ![...allowed].map(h=>'http://'+h).includes(origin)) return c.json({error:'Forbidden origin'},403);
  if (c.req.method==='POST' && !c.req.header('content-type')?.startsWith('application/json')) return c.json({error:'JSON required'},415);
  c.header('Cache-Control','no-store');
  return next();
});
app.get('/',c=>c.html(html));
app.get('/api/status',async c=>c.json(await lake.status()));
app.post('/api/query',async c=>{const b=await c.req.json();return c.json(await lake.query(b.sql));});
app.post('/api/import',async c=>c.json(await lake.importTaxi()));
app.get('/api/snapshots',async c=>c.json(await lake.snapshots()));
app.get('/api/history/:id',async c=>c.json(await lake.history(c.req.param('id'))));
app.post('/api/demo',async c=>c.json(await lake.demo()));
app.get('/api/catalog',async c=>c.json(await lake.catalog()));
app.get('/api/sources',async c=>c.json(await lake.sources()));
app.get('/api/checkpoint',async c=>c.json(await lake.checkpoint()));
app.get('/api/asset',async c=>c.json(await lake.asset(c.req.query('name'))));
app.get('/api/policy-demo',c=>c.json(policyDemo()));
app.post('/api/sync',async c=>{const b=await c.req.json();const result=await lake.sync(b.sourceId);return c.json(result);});
app.onError((e,c)=>c.json({error:e.message},400));
const server=serve({fetch:app.fetch,hostname:'127.0.0.1',port},()=>console.log(`Open Data Studio: http://127.0.0.1:${port}`));
let closing=false;
async function shutdown(){if(closing)return;closing=true;server.close();await lake.close();process.exit(0);}
process.on('SIGINT',shutdown); process.on('SIGTERM',shutdown);
