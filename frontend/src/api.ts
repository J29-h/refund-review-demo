export type ImportKind='source'|'historical-priority'|'historical-other';
export type Filters = {search?:string; code?:string; age?:string; date_from?:string;date_to?:string;include_invalid?:boolean;batch_id?:number;order_id?:string;rrn?:string};
export type Transaction = {id:number;order_id:string;rrn:string;amount:string;date:string|null;date_raw:string;code:string;age:'NEW'|'HISTORICAL';batch_id:number;created_at:string;source_row:number;source_sheet:string|null};
export type Batch = {excluded_rows:number;id:number;filename:string;uploaded_at:string;total:number|null;approved:number|null;processed:number;priority:number;other:number;date_start:string|null;date_end:string|null;scheduled_dates:string[];warnings:Warning[];processing_seconds:number|null;active:boolean;legacy_import:boolean;historical_import:boolean;skipped_rows:number;only_new_rows:boolean};
export type Warning = string | {code:string;count?:number};
export type Stats = {total:number;new:number;old:number;types:number;invalid_dates:number;priority:number;other:number;date_start:string|null;date_end:string|null;codes:{code:string;count:number}[];monthly:{month:string;count:number;percent:number}[];recent:Transaction[];active_batch:Batch|null;export_stamp:string;other_sheets:number;ranges:Record<string,{start:string|null;end:string|null}>};
export type Preview = {excluded_rows:number;quality_samples:{row:number;sheet:string|null;missing:string[];excluded:boolean}[];only_new_rows:boolean;new_rows:number;already_present:number;new_priority:number;new_other:number;kind:ImportKind;historical_import:boolean;sheets:string[];preview_id:string;filename:string;total:number;approved:number;remaining:number;priority:number;other:number;codes:string[];duplicate_file:boolean;warnings:Warning[];transaction_date_start:string|null;transaction_date_end:string|null;scheduled_dates:string[];sample:{order_id:string;rrn:string;amount:string;date:string;code:string}[]};
export type ImportResult={excluded_rows:number;only_new_rows:boolean;skipped_rows:number;historical_import:boolean;batch_id:number;inserted:number;archived:number;priority_added:number;other_errors_added:number;total_rows:number;approved_excluded:number;processing_seconds:number;warnings:Warning[]};
export type ExportEvent={id:number;filename:string;type:string;at:string;rows:number;sheets:number;by:string|null};
export class ApiError extends Error {constructor(public code:string, public details:Record<string,unknown>={}){super(code)}}
export function query(filters:Filters={}) {const q=new URLSearchParams();Object.entries(filters).forEach(([k,v])=>{if(v!==''&&v!==undefined&&v!==null)q.set(k,String(v))});return q.toString()}
export async function api<T>(path:string, init?:RequestInit):Promise<T>{
  let response:Response;
  try{response=await fetch('/api/v1'+path,{credentials:'same-origin',...init})}catch{throw new ApiError('operation_failed')}
  if(!response.ok){let payload;try{payload=await response.json()}catch{payload={}};throw new ApiError(payload.code??'validation_error',payload.details??{})}
  return response.json();
}
export async function downloadWorkbook(kind:string,filters:Filters){
  const response=await fetch('/api/v1/exports/'+kind+'?'+query(filters),{credentials:'same-origin'});
  if(!response.ok){let payload;try{payload=await response.json()}catch{payload={}};throw new ApiError(payload.code??'export_failed')}
  const name=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]??'transactions.xlsx';
  const url=URL.createObjectURL(await response.blob());const link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
