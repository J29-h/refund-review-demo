import React,{createContext,useContext,useEffect,useState,useCallback,useRef} from 'react';
import {api,ApiError,Filters,ImportResult,Preview,ImportKind} from './api';
import {Lang,translator} from './i18n';

export type LanguageTransition={phase:'cover'|'reveal';target:Lang}|null;
export type Toast={id:number;title:string;message:string;kind:'success'|'error';count?:number};
export type Page='home'|'dashboard'|'upload'|'transactions'|'export'|'batches';
type UploadState={only_new_rows:boolean;kind:ImportKind;stage:'empty'|'validating'|'preview'|'processing'|'complete';file:File|null;preview:Preview|null;result:ImportResult|null;error:ApiError|null;repeat:boolean};
const initialUpload:UploadState={only_new_rows:true,kind:'source',stage:'empty',file:null,preview:null,result:null,error:null,repeat:false};
type State={languageTransition:LanguageTransition;toasts:Toast[];notify:(title:string,message:string,kind?:'success'|'error',count?:number)=>void;dismissToast:(id:number)=>void;lang:Lang;setLang:(lang:Lang)=>void;t:(key:string)=>string;page:Page;navigate:(page:Page)=>void;menu:boolean;setMenu:(value:boolean)=>void;
 revision:number;refresh:()=>void;codes:string[];filters:Filters;setFilters:React.Dispatch<React.SetStateAction<Filters>>;
 exportFilters:Filters;goExport:(filters?:Filters)=>void;setExportFilters:(filters:Filters)=>void;
 upload:UploadState;setImportKind:(kind:ImportKind)=>Promise<void>;setOnlyNewRows:(value:boolean)=>Promise<void>;chooseFile:(file:File,onlyNewRows?:boolean)=>Promise<void>;cancelUpload:()=>Promise<void>;confirmUpload:()=>Promise<void>;setRepeat:(value:boolean)=>void;
};
const Context=createContext<State|null>(null);
export const useApp=()=>useContext(Context)!;
const pages:Page[]=['home','dashboard','upload','transactions','export','batches'];
function currentPage():Page{const value=location.hash.slice(1) as Page;return pages.includes(value)?value:'home'}
function initialLanguage():Lang{const chosen=new URLSearchParams(location.search).get('lang');if(chosen==='ar'||chosen==='en')return chosen;try{return localStorage.getItem('refund-review-language')==='ar'?'ar':'en'}catch{return'en'}}
export function Provider({children}:{children:React.ReactNode}){
 const [lang,chooseLanguage]=useState<Lang>(initialLanguage),[page,setPage]=useState<Page>(currentPage),[menu,setMenu]=useState(false),[revision,setRevision]=useState(0),[codes,setCodes]=useState<string[]>([]);
 const [filters,setFilters]=useState<Filters>({include_invalid:true}),[exportFilters,setExportFilters]=useState<Filters>({}),[upload,setUpload]=useState<UploadState>(initialUpload);
 const [toasts,setToasts]=useState<Toast[]>([]);const toastId=useRef(0);
 const notify=useCallback((title:string,message:string,kind:'success'|'error'='success',count?:number)=>{const id=++toastId.current;setToasts(current=>[...current.slice(-2),{id,title,message,kind,count}])},[]);
 const dismissToast=useCallback((id:number)=>setToasts(current=>current.filter(item=>item.id!==id)),[]);
 const [languageTransition,setLanguageTransition]=useState<LanguageTransition>(null);
 const languageLock=useRef(false);
 function setLang(next:Lang){
  if(next===lang||languageLock.current)return;
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){chooseLanguage(next);return}
  languageLock.current=true;setLanguageTransition({phase:'cover',target:next});
 }
 useEffect(()=>{
  if(!languageTransition)return;
  const timer=setTimeout(()=>{
   if(languageTransition.phase==='cover'){
    chooseLanguage(languageTransition.target);
    setLanguageTransition({...languageTransition,phase:'reveal'});
   }else{setLanguageTransition(null);languageLock.current=false}
  },languageTransition.phase==='cover'?400:480);
  return()=>clearTimeout(timer);
 },[languageTransition]);
 const t=translator(lang);
 useEffect(()=>{const fn=()=>{setPage(currentPage());setMenu(false)};window.addEventListener('hashchange',fn);return()=>window.removeEventListener('hashchange',fn)},[]);
 useEffect(()=>{document.documentElement.lang=lang;document.documentElement.dir=lang==='ar'?'rtl':'ltr';document.title=lang==='ar'?'Refund Review · إدارة أخطاء المعاملات':'Refund Review · Refund Review';try{localStorage.setItem('refund-review-language',lang)}catch{};const url=new URL(location.href);url.searchParams.set('lang',lang);history.replaceState(null,'',url)},[lang]);
 useEffect(()=>{let active=true;api<{codes:string[]}>('/metadata').then(value=>{if(active)setCodes(value.codes)}).catch(()=>{});return()=>{active=false}},[revision]);
 function navigate(next:Page){location.hash=next;setPage(next);setMenu(false)}
 const refresh=()=>setRevision(value=>value+1);
 function goExport(scope:Filters={}){setExportFilters({...scope});navigate('export')}
 async function setImportKind(kind:ImportKind){
  if(upload.stage==='processing'||upload.stage==='validating'||kind===upload.kind)return;
  if(upload.preview)await api('/imports/previews/'+upload.preview.preview_id,{method:'DELETE'}).catch(()=>{});
  setUpload({...initialUpload,kind,only_new_rows:upload.only_new_rows});
 }
 async function setOnlyNewRows(value:boolean){
  if(upload.stage==='processing'||upload.stage==='validating')return;
  if(upload.file)await chooseFile(upload.file,value);
  else setUpload(current=>({...current,only_new_rows:value,repeat:false}));
 }
 async function chooseFile(file:File,onlyNewRows=upload.only_new_rows){
  if(upload.stage==='processing'||upload.stage==='validating')return;
  if(upload.preview){await api('/imports/previews/'+upload.preview.preview_id,{method:'DELETE'}).catch(()=>{})}
  const kind=upload.kind;setUpload({...initialUpload,kind,only_new_rows:onlyNewRows,file,stage:'validating'});
  try{
   if(file.size>25*1024*1024)throw new ApiError('file_too_large');
   if(kind!=='source'&&!/\.xlsx$/i.test(file.name))throw new ApiError('historical_xlsx_required');
   if(!/\.(csv|xlsx)$/i.test(file.name))throw new ApiError('unsupported_format');
   const preview=await api<Preview>('/imports/preview?kind='+kind+'&only_new_rows='+onlyNewRows+'&filename='+encodeURIComponent(file.name),{method:'POST',body:file,headers:{'Content-Type':'application/octet-stream'}});
   setUpload({...initialUpload,kind,only_new_rows:onlyNewRows,file,preview,stage:'preview'});notify('fileValidated','previewOnly');
  }catch(error){setUpload({...initialUpload,kind,only_new_rows:onlyNewRows,file,error:error instanceof ApiError?error:new ApiError('operation_failed')})}
 }
 async function cancelUpload(){if(upload.stage==='processing'||upload.stage==='validating')return; if(upload.preview)await api('/imports/previews/'+upload.preview.preview_id,{method:'DELETE'}).catch(()=>{});setUpload({...initialUpload,kind:upload.kind,only_new_rows:upload.only_new_rows})}
 async function confirmUpload(){
  if(upload.stage!=='preview'||!upload.preview)return;
  setUpload(value=>({...value,stage:'processing',error:null}));
  try{const result=await api<ImportResult>('/imports/'+upload.preview.preview_id+'/confirm',{method:'POST',body:JSON.stringify({allow_repeat:upload.repeat}),headers:{'Content-Type':'application/json'}});setUpload(value=>({...value,result,stage:'complete'}));notify(result.historical_import?'historicalComplete':'completeTitle',result.only_new_rows&&result.inserted===0?'noEligibleRows':result.historical_import?'historicalSaved':'importNotification','success',result.inserted);refresh()}
  catch(error){setUpload(value=>({...value,stage:'preview',error:error instanceof ApiError?error:new ApiError('operation_failed')}))}
 }
 return <Context.Provider value={{languageTransition,toasts,notify,dismissToast,lang,setLang,t,page,navigate,menu,setMenu,revision,refresh,codes,filters,setFilters,exportFilters,goExport,setExportFilters,upload,setImportKind,setOnlyNewRows,chooseFile,cancelUpload,confirmUpload,setRepeat:value=>setUpload(current=>({...current,repeat:value}))}}>{children}</Context.Provider>
}
export function useResource<T>(url:string,revision=0){
 const [data,setData]=useState<T|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState<ApiError|null>(null),[retry,setRetry]=useState(0);
 useEffect(()=>{let active=true;setLoading(true);setError(null);api<T>(url).then(value=>{if(active)setData(value)}).catch(value=>{if(active)setError(value instanceof ApiError?value:new ApiError('operation_failed'))}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[url,revision,retry]);
 return {data,loading,error,reload:()=>setRetry(value=>value+1)};
}
