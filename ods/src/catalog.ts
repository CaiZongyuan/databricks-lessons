import type { Source } from './connectors.ts';
export type AssetKind='managed_table'|'external_file'|'volume'|'function'|'model';
export type Column={name:string;type:string};
export type Asset={name:string;kind:AssetKind;owner:string;description:string;state:'available'|'not_loaded';sourceId?:string;columns?:Column[];location?:string};
export type Grant={principal:string;resource:string;privilege:string};
// Teaching policy evaluator only. No authentication, no SQL AST enforcement.
// Exact object grants + namespace usage (not a UC-compatible inheritance engine).
export function evaluateAccess(principal:string,asset:Pick<Asset,'name'|'kind'|'owner'>,action:string,grants:Grant[]){
 const [catalog,schema,object,...extra]=asset.name.split('.');if(!catalog||!schema||!object||extra.length)throw Error('Expected catalog.schema.object');
 const supported:Record<AssetKind,string[]>={managed_table:['SELECT','MODIFY'],external_file:['READ_FILES'],volume:['READ_VOLUME','WRITE_VOLUME'],function:['EXECUTE'],model:['EXECUTE']};
 if(!supported[asset.kind].includes(action))return {allowed:false,missing:['Unsupported action']};
 const has=(resource:string,privilege:string)=>grants.some(g=>g.principal===principal&&g.resource===resource&&g.privilege===privilege);
 const checks=[[catalog,'USE_CATALOG'],[`${catalog}.${schema}`,'USE_SCHEMA'],[asset.name,action]];
 const missing=checks.filter(([r,p],i)=>!(i===2&&asset.owner===principal)&&!has(r,p)).map(([r,p])=>`${p} ON ${r}`);
 return {allowed:missing.length===0,missing};
}
export function canonicalSchema(rows:unknown[][]):string{
 const columns=rows.map(r=>({name:String(r[0]),type:String(r[1])}));
 if(!columns.length)throw Error('Empty source schema');const seen=new Set<string>();
 for(const c of columns){const name=c.name.toLowerCase();if(name.startsWith('_ods_')||seen.has(name))throw Error('Reserved or duplicate field: '+c.name);seen.add(name);}
 return JSON.stringify(columns.sort((a,b)=>a.name<b.name?-1:a.name>b.name?1:0));
}
export function managedAsset(s:Source,columns:Column[]|undefined):Asset{return {name:s.target,kind:'managed_table',owner:s.owner,description:s.description,state:columns?'available':'not_loaded',sourceId:s.id,...(columns?{columns}:{})};}
export function assertSourceSchema(id:string,rows:unknown[][]){const types=new Set(rows.map(r=>String(r[0])));const required=id==='nyc-yellow'?['tpep_pickup_datetime','PULocationID','total_amount','trip_distance']:['LocationID','Borough','Zone'];for(const k of required)if(!types.has(k))throw Error('Required column missing: '+k);return canonicalSchema(rows);}
export type Prior={key:string;sha256:string};
export function decideFile(key:string,hash:string,prior:Prior[]){const found=prior.find(p=>p.key===key);if(found)return found.sha256===hash?'skip':'conflict';return prior.some(p=>p.sha256===hash)?'duplicate-content':'load';}
