import { mkdir, readFile, writeFile, stat } from 'node:fs/promises';
import { resolve, join } from 'node:path';
export const DATA_FILE = 'yellow_tripdata_2024-01.parquet';
export const DATA_URL = 'https://d37ci6vzurychx.cloudfront.net/trip-data/' + DATA_FILE;
export type Workspace = { root: string; manifest: string; raw: string; catalog: string; lake: string; temp: string };
export function paths(root: string): Workspace {
  root = resolve(root);
  return { root, manifest: join(root,'workspace.json'), raw: join(root,'data','raw', DATA_FILE), catalog: join(root,'metadata.ducklake'), lake: join(root,'data','lake'), temp: join(root,'tmp') };
}
export async function init(root: string): Promise<Workspace> {
  const w = paths(root);
  await Promise.all([mkdir(join(w.root,'data','raw'),{recursive:true}), mkdir(w.lake,{recursive:true}), mkdir(w.temp,{recursive:true}), mkdir(join(w.root,'queries'),{recursive:true})]);
  try { await writeFile(w.manifest, JSON.stringify({formatVersion:1, name:'NYC Taxi', dataSource:{url:DATA_URL,path:'data/raw/'+DATA_FILE}}, null, 2)+'\n', {flag:'wx'}); }
  catch (e) { if ((e as NodeJS.ErrnoException).code !== 'EEXIST') throw e; }
  const m = JSON.parse(await readFile(w.manifest,'utf8'));
  if (m.formatVersion !== 1) throw new Error('Unsupported workspace format');
  return w;
}
export async function exists(path:string): Promise<boolean> {
  try { await stat(path); return true; } catch (e) { if ((e as NodeJS.ErrnoException).code==='ENOENT') return false; throw e; }
}
