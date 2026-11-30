import {useEffect,useState,useRef} from 'react';
import {ArrowLeft,ArrowRight,ArrowUpRight,ChevronDown,FileUp,FolderDown,History,HelpCircle,LayoutDashboard,List,Menu,RefreshCw,Search,ShieldCheck,X} from 'lucide-react';
import {displayDate} from './i18n';
import {Provider,useApp} from './state';
import {Dashboard,Transactions,Upload,Export,Batches} from './pages';
import './styles.css';
import welcomeArtwork from './assets/abstract-flow.svg';
import './motion.css';
import {Notifications,WelcomeSequence,StartTransition,LanguageChangeTransition} from './feedback';
import './reference-motion.css';
import {Onboarding,needsOnboarding,rememberOnboarding} from './onboarding';

function LanguageSwitch(){const {lang,setLang,t,languageTransition}=useApp();return <div className="language-switch" aria-label={t('language')}><button className={lang==='en'?'selected':''} disabled={!!languageTransition} onClick={()=>setLang('en')} lang="en" aria-pressed={lang==='en'}>EN</button><span>/</span><button className={lang==='ar'?'selected':''} disabled={!!languageTransition} onClick={()=>setLang('ar')} lang="ar" aria-pressed={lang==='ar'}>العربية</button></div>}
function Welcome({onStart,starting}:{onStart:()=>void;starting:boolean}){const {lang,t}=useApp();return <main className="welcome"><WelcomeSequence/><div className="welcome-brand"><span className="brand-square">R</span><div><strong>{t('system')}</strong><span>{t('management')}</span></div></div><div className="welcome-language"><LanguageSwitch/></div><div className="welcome-copy"><span className="eyebrow">Refund Review / TRANSACTION REVIEW</span><h1>{t('welcome')}</h1><p>{t('welcomeText')}</p><button className="button primary welcome-start" disabled={starting} onClick={onStart}>{t('start')}{lang==='ar'?<ArrowLeft size={18}/>:<ArrowRight size={18}/>}</button><div className="welcome-private"><ShieldCheck size={15}/>{t('private')}</div></div>
 <div className="welcome-art" aria-hidden="true"><img src={welcomeArtwork} alt="" width="686" height="902" draggable={false}/></div><div className="welcome-footer"><span>Refund Review</span><span>{t('recordsKept')}</span><small>02.0</small><small className="welcome-copyright" dir="ltr">© {new Date().getFullYear()} JAM. All rights reserved.</small></div></main>}
function Workspace({onHelp}:{onHelp:()=>void}){
 const {page,navigate,t,lang,menu,setMenu,refresh,setFilters,upload}=useApp();const [now,setNow]=useState(new Date()),[search,setSearch]=useState('');
 useEffect(()=>{const timer=setInterval(()=>setNow(new Date()),30000);return()=>clearInterval(timer)},[]);
 const title=page==='dashboard'?t('overview'):page==='upload'?t(upload.stage==='processing'?'processing':upload.stage==='complete'?'complete':'upload'):t(page==='batches'?'batchHistory':page);
 const description=page==='dashboard'?t('overviewDesc'):page==='upload'?t('uploadDesc'):page==='transactions'?t('transactionsDesc'):page==='export'?t('exportDesc'):t('recordsKept');
 const links=[{id:'dashboard' as const,key:'overview',icon:LayoutDashboard},{id:'upload' as const,key:'upload',icon:FileUp},{id:'transactions' as const,key:'transactions',icon:List},{id:'export' as const,key:'export',icon:FolderDown}];
 return <div className="application"><a className="skip-link" href="#main" onClick={event=>{event.preventDefault();document.getElementById('main')?.focus()}}>{t('overview')}</a>{menu&&<button className="sidebar-scrim" aria-label={t('close')} onClick={()=>setMenu(false)}/>}<aside className={'sidebar '+(menu?'open':'')}><button className="brand" onClick={()=>navigate('home')} aria-label={t('home')}><span className="brand-symbol">R<span/></span><strong>Refund Review</strong><small>REFUND REVIEW</small></button><button className="mobile-close icon-button" onClick={()=>setMenu(false)} aria-label={t('close')}><X size={21}/></button><div className="nav-caption">{lang==='ar'?'مساحة العمل':'WORKSPACE'}</div><nav data-tour="navigation" aria-label={t('menu')}>{links.map(({id,key,icon:Icon})=><button key={id} className={'nav-link '+(page===id?'active':'')} aria-current={page===id?'page':undefined} onClick={()=>navigate(id)}><Icon size={18} strokeWidth={1.6}/><span>{t(key)}</span>{page===id&&<i/>}</button>)}<div className="nav-separator"/><button className={'nav-link '+(page==='batches'?'active':'')} aria-current={page==='batches'?'page':undefined} onClick={()=>navigate('batches')}><History size={18} strokeWidth={1.6}/><span>{t('batches')}</span></button></nav><div className="sidebar-bottom"><button className="nav-link tour-help" data-tour="help" onClick={onHelp}><HelpCircle size={18}/><span>{t('tourHelp')}</span></button><LanguageSwitch/><div className="workspace-private"><span className="status-dot"/><div><strong>{t('local')}</strong><small>{t('private')}</small></div></div></div></aside>
 <div className="workspace"><header className="topbar"><div className="header-title"><button className="mobile-menu icon-button" aria-label={t('menu')} onClick={()=>setMenu(true)}><Menu size={22}/></button><div><div className="breadcrumb">Refund Review <span>/</span> {t('management')}</div><h1>{title}</h1><p>{page==='dashboard'?displayDate(now.toISOString(),lang,true)+' · '+t('timeZone'):description}</p></div></div><div className="header-tools"><form className="global-search" onSubmit={event=>{event.preventDefault();setFilters({search,include_invalid:true});navigate('transactions')}}><Search size={16}/><input aria-label={t('search')} placeholder={t('search')} value={search} onChange={event=>setSearch(event.target.value)}/><kbd>↵</kbd></form><LanguageSwitch/><button className="icon-button refresh-button" title={t('refresh')} aria-label={t('refresh')} onClick={refresh}><RefreshCw size={17}/></button><div className="workspace-badge"><span className="avatar">D</span><div><strong>{t('local')}</strong><small>Refund Review</small></div></div></div></header>
 <main id="main" tabIndex={-1} className="content" data-page={page} key={page}>{page==='dashboard'?<Dashboard/>:page==='upload'?<Upload/>:page==='transactions'?<Transactions/>:page==='export'?<Export/>:<Batches/>}</main><footer className="app-footer"><span>Refund Review · {t('management')}</span><span>{t('private')}<ShieldCheck size={12}/></span></footer></div></div>
}
function Router(){
 const {page,navigate,upload}=useApp();const [tourOpen,setTourOpen]=useState(false);const pendingTour=useRef(needsOnboarding());const [phase,setPhase]=useState<'idle'|'cover'|'reveal'>('idle');
 const locked=useRef(false),navigation=useRef(navigate);navigation.current=navigate;
 useEffect(()=>{
  if(phase==='idle')return;
  const timer=setTimeout(()=>{
   if(phase==='cover'){navigation.current('dashboard');setPhase('reveal')}
   else{setPhase('idle');locked.current=false;document.getElementById('main')?.focus({preventScroll:true})}
  },phase==='cover'?560:700);
  return()=>clearTimeout(timer);
 },[phase]);
 useEffect(()=>{if(page!=='home'&&phase==='idle'&&upload.stage==='empty'&&pendingTour.current){pendingTour.current=false;setTourOpen(true)}},[page,phase,upload.stage]);
 function closeTour(){rememberOnboarding();pendingTour.current=false;setTourOpen(false)}
 function start(){
  if(locked.current)return;
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){navigate('dashboard');return}
  locked.current=true;setPhase('cover');
 }
 return <>{page==='home'?<Welcome onStart={start} starting={phase!=='idle'}/>:<Workspace onHelp={()=>setTourOpen(true)}/>}{phase!=='idle'&&<StartTransition phase={phase}/>} {tourOpen&&page!=='home'&&<Onboarding onClose={closeTour}/>}</>
}
export default function App(){return <Provider><Router/><LanguageChangeTransition/><Notifications/></Provider>}
