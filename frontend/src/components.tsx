import {priorityCode} from './policy';
import {useEffect,useRef} from 'react';
import {AlertTriangle,ArrowDownLeft,ArrowUpRight,CheckCircle2,ChevronLeft,ChevronRight,Loader2,Search,X} from 'lucide-react';
import {ApiError,Transaction,Warning} from './api';
import {displayDate,n} from './i18n';
import {useApp} from './state';
import {FoldingLoader} from './feedback';

export function Loading(){const {t}=useApp();return <div className="loading" role="status"><FoldingLoader small/><span>{t('loading')}</span></div>}
export function ErrorNotice({error,retry}:{error:ApiError|null;retry?:()=>void}){const {t}=useApp();if(!error)return null;return <div className="notice error" role="alert"><AlertTriangle size={18}/><div><strong>{t(error.code)}</strong>{Array.isArray(error.details.columns)&&<p dir="ltr">{(error.details.columns as string[]).join(' · ')}</p>}{typeof error.details.sheet==='string'&&<p><bdi>{error.details.sheet}</bdi></p>}{retry&&<button className="text-button" onClick={retry}>{t('retry')}</button>}</div></div>}
export function Notes({items}:{items:Warning[]}){const {t}=useApp();return <>{items.map((item,index)=><div className="notice warning" key={index}><AlertTriangle size={17}/><span>{typeof item==='string'?item:t(item.code)}{typeof item!=='string'&&item.count!==undefined?` (${n(item.count)})`:''}</span></div>)}</>}
export function Empty({message}:{message?:string}){const {t}=useApp();return <div className="empty"><Search size={25}/><p>{message??t('noData')}</p></div>}
export function SectionTitle({title,note,action}:{title:string;note?:string;action?:React.ReactNode}){return <div className="section-heading"><div><h2>{title}</h2>{note&&<p>{note}</p>}</div>{action}</div>}
export function Badge({age}:{age:string}){const {t}=useApp();return <span className={'badge '+(age==='NEW'?'new':'old')}>{t(age==='NEW'?'recently':'historical')}</span>}
export function TransactionTable({rows,onSelect,compact=false}:{rows:Transaction[];onSelect?:(id:number)=>void;compact?:boolean}){
 const {t,lang}=useApp();if(!rows.length)return <Empty message={t('noResults')}/>;
 return <div className="table-scroll"><table><thead><tr>{['order','rrn','amount','date','code','age'].map(key=><th key={key}>{t(key)}</th>)}{onSelect&&<th><span className="sr-only">{t('details')}</span></th>}</tr></thead><tbody>{rows.map(row=><tr key={row.id} className={onSelect?'interactive':''}>
  <td><bdi className="identifier">{onSelect?<button className="record-link" onClick={()=>onSelect(row.id)}>{row.order_id||'—'}</button>:row.order_id||'—'}</bdi></td><td><bdi className="identifier">{row.rrn||'—'}</bdi></td><td><bdi dir="ltr">{row.amount||'—'}</bdi></td><td className="date-cell">{row.date?displayDate(row.date,lang):row.date_raw||'—'}</td><td><bdi className={'code '+(row.code===priorityCode?'primary':'')}>{row.code==='EMPTY'?t('unspecified'):row.code}</bdi></td><td><Badge age={row.age}/></td>{onSelect&&<td><button className="icon-button" onClick={()=>onSelect(row.id)} aria-label={t('details')}>{lang==='ar'?<ArrowDownLeft size={16}/>:<ArrowUpRight size={16}/>}</button></td>}
 </tr>)}</tbody></table></div>
}
export function Pager({page,total,size,onPage}:{page:number;total:number;size:number;onPage:(page:number)=>void}){
 const {t,lang}=useApp();const pages=Math.max(1,Math.ceil(total/size));return <div className="pagination"><span>{n(total?((page-1)*size+1):0)}–{n(Math.min(page*size,total))} {t('of')} {n(total)}</span><div><button className="button ghost small" disabled={page<=1} onClick={()=>onPage(page-1)}>{lang==='ar'?<ChevronRight size={16}/>:<ChevronLeft size={16}/>} {t('previous')}</button><span className="page-count">{page} / {pages}</span><button className="button ghost small" disabled={page>=pages} onClick={()=>onPage(page+1)}>{t('next')} {lang==='ar'?<ChevronLeft size={16}/>:<ChevronRight size={16}/>}</button></div></div>
}
export function Modal({title,children,onClose}:{title:string;children:React.ReactNode;onClose:()=>void}){
 const ref=useRef<HTMLDialogElement>(null);const {t}=useApp();useEffect(()=>{const dialog=ref.current!;dialog.showModal();return()=>dialog.close()},[]);
 return <dialog ref={ref} className="modal" onCancel={event=>{event.preventDefault();onClose()}} onClick={event=>{if(event.target===ref.current)onClose()}}><div className="modal-heading"><h2>{title}</h2><button className="icon-button" aria-label={t('close')} onClick={onClose}><X size={20}/></button></div>{children}</dialog>
}
export function Folder({light=false}:{light?:boolean}){
 return <div className={'folder animated-folder '+(light?'light':'')} aria-hidden="true"><div className="folder-body"><span className="folder-back"/><span className="folder-paper paper-one"/><span className="folder-paper paper-two"/><span className="folder-paper paper-three"/><span className="folder-front"><span className="folder-stitch"/><span className="folder-emblem">{light?'•••':priorityCode}</span></span></div><span className="folder-shadow"/></div>
}
