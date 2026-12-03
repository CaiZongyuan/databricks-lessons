export const sqlLiteral = (s:string) => "'"+s.replaceAll("'","''")+"'";
export function selectSql(input:unknown, limit=500): string {
  if (typeof input!=='string' || input.length>20000) throw new Error('Expected SQL string (max 20k characters)');
  const sql=input.trim().replace(/;\s*$/, '');
  if (!/^(SELECT|WITH)\b/i.test(sql) || sql.includes(';')) throw new Error('Use one SELECT/WITH statement; semicolons inside the statement are not supported');
  if (!Number.isInteger(limit)||limit<1||limit>5000) throw new Error('Invalid preview limit');
  // UX guard only. Not a sandbox: trusted SQL can invoke file-reading functions.
  return `SELECT * FROM (${sql}\n) AS _preview LIMIT ${limit+1}`;
}
export function snapshotId(value:unknown): string {
  const s=String(value);
  if (!/^(0|[1-9][0-9]{0,18})$/.test(s) || BigInt(s)>9223372036854775807n) throw new Error('Invalid snapshot id');
  return s;
}
export class SerialQueue {
  private tail: Promise<unknown> = Promise.resolve();
  run<T>(fn:()=>Promise<T>):Promise<T> {
    const work=this.tail.then(fn);
    this.tail=work.catch(()=>undefined);
    return work;
  }
}
