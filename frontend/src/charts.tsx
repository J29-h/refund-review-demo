import {priorityCode} from './policy';
import {Stats} from './api';
import {n} from './i18n';
import {useApp} from './state';
import {Empty} from './components';

export function ErrorBars({data}:{data:Stats['codes']}){
 const {t}=useApp();if(!data.length)return <Empty/>;const max=Math.max(...data.map(row=>row.count),1),width=Math.max(540,data.length*42),height=208;
 return <div className="bar-scroll" dir="ltr"><svg viewBox={`0 0 ${width} 264`} style={{minWidth:width}} className="bars" role="img" aria-label={t('byCode')}>
 {[0,.25,.5,.75,1].map(tick=><line key={tick} x1="8" x2={width-8} y1={height-tick*(height-16)} y2={height-tick*(height-16)} stroke="#e7eef1" strokeDasharray="3 4"/>)}
 {data.map((row,index)=>{const step=width/data.length,w=Math.min(step*.48,28),h=row.count/max*(height-18),x=index*step+(step-w)/2;return <g key={row.code}><title>{row.code}: {n(row.count)}</title><rect className="chart-bar" style={{animationDelay:`${Math.min(index*18,220)}ms`}} x={x} y={height-h} width={w} height={Math.max(h,2)} rx="4" fill={row.code===priorityCode?'#006f86':'#39a9b7'}/><text x={x+w/2} y={height+24} textAnchor="middle" fontSize="11" fill="#6e8995">{row.code==='EMPTY'?'—':row.code}</text></g>})}</svg></div>
}
export function ErrorDonut({data}:{data:Stats}){
 const {t}=useApp();if(!data.total)return <Empty/>;const percent=data.priority/data.total*100;
 return <div className="donut-block"><div className="donut" style={{background:`conic-gradient(#006f86 0 ${percent}%,#a5d5de ${percent}% 100%)`}} role="img" aria-label={`${t('priority')}: ${n(data.priority)}, ${t('other')}: ${n(data.other)}`}><div><strong>{n(data.total)}</strong><span>{t('total')}</span></div></div><div className="donut-legend"><span><i/>{t('priority')} <b>{n(data.priority)}</b></span><span><i/>{t('other')} <b>{n(data.other)}</b></span></div></div>
}
export function MonthlyChart({data}:{data:Stats['monthly']}){
 const {lang,t}=useApp();if(!data.length)return <Empty/>;const width=920,height=210,pad=30,max=Math.max(...data.map(row=>row.count),1);const points=data.map((row,index)=>`${pad+index*(width-pad*2)/Math.max(data.length-1,1)},${height-pad-row.count/max*(height-pad*2)}`).join(' ');
 return <div className="trend-scroll" dir="ltr"><svg viewBox={`0 0 ${width} ${height+34}`} role="img" aria-label={t('monthly')}><defs><linearGradient id="trendFade" x2="0" y2="1"><stop stopColor="#39a9b7" stopOpacity=".2"/><stop offset="1" stopColor="#39a9b7" stopOpacity="0"/></linearGradient></defs>
 {[0,.5,1].map(v=><g key={v}><line x1={pad} x2={width-pad} y1={height-pad-v*(height-pad*2)} y2={height-pad-v*(height-pad*2)} stroke="#e5edf0" strokeDasharray="4 4"/><text x="2" y={height-pad-v*(height-pad*2)-7} fontSize="10" fill="#91a6ae">{n(Math.round(max*v))}</text></g>)}
 <polygon className="trend-area" points={`${pad},${height-pad} ${points} ${width-pad},${height-pad}`} fill="url(#trendFade)"/><polyline className="trend-line" pathLength={1} points={points} fill="none" stroke="#007e96" strokeWidth="2.5" strokeLinejoin="round"/>
 {data.map((row,index)=>{const x=pad+index*(width-pad*2)/Math.max(data.length-1,1),y=height-pad-row.count/max*(height-pad*2);return <g key={row.month}><title>{row.month}: {n(row.count)} ({row.percent}%)</title><circle cx={x} cy={y} r="4.5" fill="#007e96" stroke="white" strokeWidth="2"/><text x={x} y={height+8} textAnchor="middle" fill="#6e8995" fontSize="11">{new Intl.DateTimeFormat(lang==='ar'?'ar-SA-u-ca-gregory-nu-latn':'en-GB',{month:'short'}).format(new Date(row.month+'-15T12:00:00'))}</text><text x={x} y={height+25} textAnchor="middle" fill="#9aafb7" fontSize="9">{row.month.slice(0,4)}</text></g>})}</svg></div>
}
