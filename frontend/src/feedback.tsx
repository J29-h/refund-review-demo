import {useEffect,useState} from 'react';
import {Check,FileCheck2,TriangleAlert,X} from 'lucide-react';
import {useApp,Toast} from './state';
import {n} from './i18n';

/** Shared loader for real pending requests; it does not imply a percentage. */
export function FoldingLoader({small=false}:{small?:boolean}){
 return <span className={'fold-loader '+(small?'compact':'')} aria-hidden="true"><span className="fold-tiles">{[0,1,2,3].map(index=><i key={index}/>)}</span><span className="fold-shadow"/></span>
}

function ToastCard({toast}:{toast:Toast}){
 const {t,dismissToast}=useApp();const [paused,setPaused]=useState(false),[leaving,setLeaving]=useState(false);
 useEffect(()=>{if(paused||leaving)return;const timer=setTimeout(()=>setLeaving(true),8000);return()=>clearTimeout(timer)},[paused,leaving]);
 useEffect(()=>{if(!leaving)return;const timer=setTimeout(()=>dismissToast(toast.id),220);return()=>clearTimeout(timer)},[leaving,toast.id,dismissToast]);
 const failure=toast.kind==='error';
 return <section className={'feedback-toast '+(failure?'error ':'')+(leaving?'leaving':'')} onMouseEnter={()=>setPaused(true)} onMouseLeave={()=>setPaused(false)} onFocus={()=>setPaused(true)} onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget as Node))setPaused(false)}} aria-label={t(toast.title)}>
  <div className="toast-symbol">{failure?<TriangleAlert size={23}/>:<FileCheck2 size={25}/>}<span>{failure?'!':<Check size={10}/>}</span></div>
  <div className="toast-copy"><strong>{t(toast.title)}</strong><p>{t(toast.message)}{toast.count!==undefined&&<bdi> · {n(toast.count)} {t('records')}</bdi>}</p></div>
  <button className="icon-button toast-close" aria-label={t('close')} onClick={()=>setLeaving(true)}><X size={17}/></button>
 </section>
}

export function Notifications(){
 const {toasts,t}=useApp();
 return <aside className="toast-stack" aria-label={t('notifications')} aria-live="polite" aria-atomic="false" aria-relevant="additions text">{toasts.map(toast=><ToastCard key={toast.id} toast={toast}/>)}</aside>
}

/** Four covers reveal the welcome view in sequence, then leave the DOM. */
export function WelcomeSequence(){
 const [visible,setVisible]=useState(()=>{
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return false;
  try{if(sessionStorage.getItem('refund-review-intro-v3'))return false}catch{}
  return true;
 });
 useEffect(()=>{
  if(!visible)return;
  try{sessionStorage.setItem('refund-review-intro-v3','1')}catch{}
  const timer=setTimeout(()=>setVisible(false),2300);
  return()=>clearTimeout(timer);
 },[visible]);
 if(!visible)return null;
 return <div className="welcome-sequence" aria-hidden="true"><i/><i/><i/><i/><div className="sequence-brand"><span>D</span><span>F</span><span>R</span><b/></div></div>
}

/** Persisted by Router while the welcome page swaps to the workspace. */
export function StartTransition({phase}:{phase:'cover'|'reveal'}){
 return <div className={'start-transition '+phase} aria-hidden="true"><i/><i/><i/><i/><span>Refund Review</span></div>
}

/** Change text and layout only after the language cover reaches the screen. */
export function LanguageChangeTransition(){
 const {languageTransition}=useApp();
 if(!languageTransition)return null;
 return <div className={'start-transition language-transition '+languageTransition.phase} aria-hidden="true"><i/><i/><i/><i/><span>{languageTransition.target==='ar'?'العربية':'English'}</span></div>
}
