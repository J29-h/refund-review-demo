import {useEffect,useLayoutEffect,useRef,useState} from 'react';
import {ArrowLeft,ArrowRight,Check,Hand,HelpCircle,X} from 'lucide-react';
import {useApp,Page} from './state';
import './onboarding.css';

type Step={title:string;body:string;target:string;page?:Page;sidebar?:boolean};
const steps:Step[]=[
 {title:'tourNavTitle',body:'tourNavBody',target:'[data-tour="navigation"]',page:'dashboard',sidebar:true},
 {title:'tourDashboard',body:'tourStatsBody',target:'[data-tour="stats"]',page:'dashboard'},
 {title:'monthly',body:'tourMonthlyBody',target:'[data-tour="monthly"]',page:'dashboard'},
 {title:'tourUpload',body:'tourModesBody',target:'[data-tour="import-modes"]',page:'upload'},
 {title:'onlyNewRows',body:'tourIncrementalBody',target:'[data-tour="incremental"]',page:'upload'},
 {title:'browse',body:'tourBrowseBody',target:'[data-tour="browse"],[data-tour="upload-result"]',page:'upload'},
 {title:'tourReview',body:'tourReviewBody',target:'[data-tour="review"],[data-tour="quality"],[data-tour="upload-result"]',page:'upload'},
 {title:'tourTransactions',body:'tourFiltersBody',target:'[data-tour="filters"]',page:'transactions'},
 {title:'priority',body:'tourExportPriorityBody',target:'[data-tour="export-priority"]',page:'export'},
 {title:'other',body:'tourExportOtherBody',target:'[data-tour="export-other"]',page:'export'},
 {title:'tourBatches',body:'tourBatchesBody',target:'[data-tour="batches"]',page:'batches'},
 {title:'tourHelp',body:'tourHelpBody',target:'[data-tour="help"]',sidebar:true},
];
export const TOUR_KEY='refund-review-onboarding-v2';
export function needsOnboarding(){try{return localStorage.getItem(TOUR_KEY)!=='seen'}catch{return true}}
export function rememberOnboarding(){try{localStorage.setItem(TOUR_KEY,'seen')}catch{}}

type Box={x:number;y:number;width:number;height:number};
const clamp=(n:number,min:number,max:number)=>Math.min(Math.max(n,min),Math.max(min,max));
function sameBox(a:Box|null,b:Box|null){return a===b||!!a&&!!b&&Object.keys(a).every(key=>Math.abs(a[key as keyof Box]-b[key as keyof Box])<1)}

export function Onboarding({onClose}:{onClose:()=>void}){
 const {t,lang,navigate,page,upload,setMenu,menu}=useApp();
 const [started,setStarted]=useState(false);
 const [index,setIndex]=useState(0),[box,setBox]=useState<Box|null>(null);
 const [viewport,setViewport]=useState({width:window.innerWidth,height:window.innerHeight});
 const [size,setSize]=useState({width:360,height:270});
 const panel=useRef<HTMLDivElement>(null),heading=useRef<HTMLHeadingElement>(null);
 const opener=useRef<HTMLElement|null>(null),initialMenu=useRef(menu),initialScroll=useRef(window.scrollY);
 const step=steps[index],last=index===steps.length-1;
 const busy=upload.stage==='processing'||upload.stage==='validating';
 // The background stays visible through the spotlight but cannot submit actions.
 // Native inert plus the dialog focus trap keep keyboard interaction in the tour.
 useEffect(()=>{
  opener.current=document.activeElement as HTMLElement;
  const application=document.querySelector<HTMLElement>('.application');
  const wasInert=application?.inert??false;if(application)application.inert=true;
  return()=>{
   if(application)application.inert=wasInert;
   setMenu(initialMenu.current);
   window.scrollTo({top:initialScroll.current,behavior:'instant'});
   if(opener.current?.isConnected)opener.current.focus({preventScroll:true});
   else document.getElementById('main')?.focus({preventScroll:true});
  };
 },[]);
 useLayoutEffect(()=>{
  if(!started){heading.current?.focus({preventScroll:true});return}
  if(step.page&&step.page!==page)navigate(step.page);
  setBox(null);heading.current?.focus({preventScroll:true});
 },[index,started]);
 useLayoutEffect(()=>{
  const syncMenu=()=>{const desired=started&&!!step.sidebar&&window.matchMedia('(max-width: 850px)').matches;if(menu!==desired)setMenu(desired)};
  syncMenu();window.addEventListener('resize',syncMenu);return()=>window.removeEventListener('resize',syncMenu);
 },[index,page,menu,started]);
 useLayoutEffect(()=>{
  if(!started){setBox(null);return}
  let frame=0,scrolled:Element|null=null,observed:Element|null=null;
  const measure=()=>{
   frame=0;
   const width=document.documentElement.clientWidth,height=window.innerHeight;
   setViewport(old=>old.width===width&&old.height===height?old:{width,height});
   const elements=Array.from(document.querySelectorAll<HTMLElement>(step.target));
   const element=elements.find(node=>{const r=node.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(node).visibility!=='hidden'});
   if(!element){setBox(old=>old===null?old:null);return}
   if(element!==observed){targetResize.disconnect();targetResize.observe(element);observed=element}
   let r=element.getBoundingClientRect();
   if(scrolled!==element){
    scrolled=element;
    if(r.top<20||r.bottom>height-20||r.left<0||r.right>width)element.scrollIntoView({block:r.height>height-40?'start':'center',inline:'nearest',behavior:'instant'});
    r=element.getBoundingClientRect();
    const tooltipHeight=panel.current?.getBoundingClientRect().height??270;
    const noSide=r.left<380&&width-r.right<380;
    if(noSide&&r.height+tooltipHeight+60<height&&r.top<tooltipHeight+32&&height-r.bottom<tooltipHeight+32){
     window.scrollBy({top:r.top-20,behavior:'instant'});r=element.getBoundingClientRect();
    }
   }
   if(r.right<=0||r.left>=width||r.bottom<=0||r.top>=height){setBox(null);return}
   const x=clamp(r.left-7,8,width-16),y=clamp(r.top-7,8,height-16);
   const next={x,y,width:Math.max(0,Math.min(r.right+7,width-8)-x),height:Math.max(0,Math.min(r.bottom+7,height-8)-y)};
   setBox(old=>sameBox(old,next)?old:next);
  };
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(measure)};
  const targetResize=new ResizeObserver(schedule),mutation=new MutationObserver(schedule);
  mutation.observe(document.querySelector('.application')!,{childList:true,subtree:true});
  const application=document.querySelector('.application')!;
  const stopAnimation=()=>schedule();application.addEventListener('animationend',stopAnimation,true);application.addEventListener('transitionend',stopAnimation,true);
  window.addEventListener('resize',schedule);window.addEventListener('scroll',schedule,true);
  measure();
  return()=>{cancelAnimationFrame(frame);targetResize.disconnect();mutation.disconnect();window.removeEventListener('resize',schedule);window.removeEventListener('scroll',schedule,true);application.removeEventListener('animationend',stopAnimation,true);application.removeEventListener('transitionend',stopAnimation,true)};
 },[index,page,menu,upload.stage,started]);
 useLayoutEffect(()=>{
  const measure=()=>{if(!panel.current)return;const r=panel.current.getBoundingClientRect();setSize(old=>old.width===r.width&&old.height===r.height?old:{width:r.width,height:r.height})};
  const observer=new ResizeObserver(measure);observer.observe(panel.current!);measure();return()=>observer.disconnect();
 },[]);
 const gap=18,pad=14,w=size.width,h=size.height,vw=viewport.width,vh=viewport.height;
 let left=(vw-w)/2,top=(vh-h)/2,side='none';
 if(box){
  const midX=box.x+box.width/2,midY=box.y+box.height/2;
  const candidates=[
   {side:'bottom',left:clamp(midX-w/2,pad,vw-w-pad),top:box.y+box.height+gap,room:vh-(box.y+box.height)-gap-pad>=h},
   {side:'top',left:clamp(midX-w/2,pad,vw-w-pad),top:box.y-h-gap,room:box.y-gap-pad>=h},
   {side:'left',left:box.x-w-gap,top:clamp(midY-h/2,pad,vh-h-pad),room:box.x-gap-pad>=w},
   {side:'right',left:box.x+box.width+gap,top:clamp(midY-h/2,pad,vh-h-pad),room:vw-(box.x+box.width)-gap-pad>=w},
  ];
  // Prefer beside tall targets and below short controls; never cover a target
  // when a full tooltip fits on another side of it.
  if(box.height>120)candidates.sort((a,b)=>Number(['left','right'].includes(b.side))-Number(['left','right'].includes(a.side)));
  const choice=candidates.find(c=>c.room);
  if(choice){left=choice.left;top=choice.top;side=choice.side}
  else{top=box.y>vh/2?pad:vh-h-pad;left=clamp(midX-w/2,pad,vw-w-pad);side=box.y>vh/2?'top':'bottom'}
 }
 left=clamp(left,pad,vw-w-pad);top=clamp(top,pad,vh-h-pad);
 const arrowX=box?clamp(box.x+box.width/2-left,24,w-24):0,arrowY=box?clamp(box.y+box.height/2-top,24,h-24):0;
 function change(next:number){setIndex(next)}
 function keyboard(event:React.KeyboardEvent){
  if(event.key==='Escape'){event.preventDefault();onClose();return}
  if(event.key!=='Tab')return;
  const controls=Array.from(panel.current!.querySelectorAll<HTMLElement>('button:not(:disabled),a[href]'));
  const first=controls[0],last=controls.at(-1);
  if(event.shiftKey&&(document.activeElement===first||document.activeElement===heading.current)){event.preventDefault();last?.focus()}
  else if(!event.shiftKey&&(document.activeElement===last||document.activeElement===heading.current)){event.preventDefault();first?.focus()}
 }
 let body=step.body;
 if(index===5&&busy)body='tourBusyBody';
 else if(index===5&&upload.stage==='complete')body='tourSavedBody';
 else if(index===6&&!upload.preview)body=upload.stage==='complete'?'tourSavedBody':busy?'tourBusyBody':'tourReviewEmptyBody';
 return <div className="tour-layer" onKeyDown={keyboard}>
  <div className="tour-shield" aria-hidden="true"/>
  <svg className="tour-shade" width={vw} height={vh} aria-hidden="true"><defs><mask id="tour-cutout"><rect width="100%" height="100%" fill="white"/>{box&&<rect {...box} rx="12" fill="black"/>}</mask></defs><rect width="100%" height="100%" fill="#002d3c" fillOpacity=".68" mask="url(#tour-cutout)"/></svg>
  {box&&<div className="tour-spotlight" style={{left:box.x,top:box.y,width:box.width,height:box.height}} aria-hidden="true"><span className="tour-target-number">{index+1}</span></div>}
  <div ref={panel} className={'tour-tooltip '+(!started?'tour-intro':'')} role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-description" style={{left,top}} data-side={side}>
   {box&&side!=='none'&&<i className={'tour-arrow '+side} style={side==='top'||side==='bottom'?{left:arrowX}:{top:arrowY}} aria-hidden="true"/>}
   <div className="tour-header"><span className="tour-brand">Refund Review <small>{t('tourLabel')}</small></span><button className="icon-button" aria-label={t('tourClose')} onClick={onClose}><X size={17}/></button></div>
   {started&&<div className="tour-progress" aria-label={t('tourProgress')}><span>{index+1} / {steps.length}</span><div>{steps.map((_,i)=><i key={i} className={i<=index?'passed':''}/>)}</div></div>}
   <div className="tour-copy">{!started&&<div className="tour-intro-mark" aria-hidden="true"><Hand size={30}/></div>}<h2 id="tour-title" tabIndex={-1} ref={heading}>{t(started?step.title:'tourIntroTitle')}</h2><p id="tour-description">{t(started?body:'tourIntroBody')}</p>{started&&!box&&<p className="tour-waiting" role="status">{t('tourTargetWaiting')}</p>}</div>
   <div className="tour-actions"><button className="text-button" onClick={onClose}>{t(started?'tourSkip':'tourNotNow')}</button><div>{started&&index>0&&<button className="button ghost small" onClick={()=>change(index-1)}>{t('previous')}</button>}<button className="button primary small" onClick={()=>!started?setStarted(true):last?onClose():change(index+1)}>{t(!started?'tourBegin':last?'tourFinish':'next')}{started&&last?<Check size={15}/>:lang==='ar'?<ArrowLeft size={15}/>:<ArrowRight size={15}/>}</button></div></div>
   <a className="tour-guide" href="/guide" target="_blank" rel="noreferrer"><HelpCircle size={12}/>{t('guide')}</a>
  </div>
 </div>
}
