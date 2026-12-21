import {useId} from 'react';
import {brand, colors as c} from '../config';
import {settle} from '../motion';

export function Mark({size=50, t=40, light=false}:{size?:number;t?:number;light?:boolean}) {
  const p = settle(t, 26);
  return <svg width={size} height={size} viewBox="0 0 40 40" fill="none" overflow="visible">
    <path opacity={p} transform={'translate(0 '+(p-1)*10+')'} fill={light?'#bed5ff':c.logo[0]} d="M3 10 15 3v12L3 22zm22 15 12-7v12L25 37z"/>
    <path opacity={p} transform={'translate('+(p-1)*23+' '+(1-p)*13+')'} fill={light?'white':c.logo[1]} d="M3 26 37 6v9L3 35z"/>
    <path opacity={p} fill={light?'#e0eaff':c.logo[2]} d="M3 26 15 19v9L3 35zm22-13L37 6v9l-12 7z"/>
  </svg>;
}
export function Brand({size=38,light=false}:{size?:number;light?:boolean}) {
  return <div className="flex items-center" style={{gap:size*.23,color:light?'white':c.ink,fontWeight:700,fontSize:size,letterSpacing:-1}}>
    <Mark size={size*1.15} light={light}/>{brand.word}
  </div>;
}

// 沿用标志的斜切角度。前后纸面速度不同，缓慢移动时保留清晰的折边。
export function Backdrop({f,dark=false,side=false}:{f:number;dark?:boolean;side?:boolean}) {
  const key = useId().replace(/[^a-zA-Z0-9]/g,'');
  const edge = key + 'edge', face = key + 'face', shine = key + 'light';
  const d = Math.sin(f/100)*26;
  return <div className="absolute inset-0 overflow-hidden" style={{
    background: dark ? 'radial-gradient(ellipse at 73% 109%, #1f56cd 0%, #0d2661 36%, #081836 79%)'
      : 'radial-gradient(ellipse at 78% 48%, #fff 0%, #f6faff 45%, #e9f1ff 100%)'}}>
    <svg viewBox="0 0 1920 1080" width={1920} height={1080} className="absolute inset-0">
      <defs>
        <linearGradient id={edge} x1="0" x2="1" y1="1" y2="0">
          <stop stopColor={dark?'#245dfd':'#a4c3fe'} stopOpacity=".05"/>
          <stop offset=".63" stopColor={dark?'#477bfa':'#a4c3ff'} stopOpacity=".58"/>
          <stop offset="1" stopColor={dark?'#75baff':'#edf6ff'}/>
        </linearGradient>
        <linearGradient id={face} x2=".9" y2=".6">
          <stop stopColor={dark?'#10295d':'#fff'} stopOpacity="0"/>
          <stop offset="1" stopColor={dark?'#1647b7':'#cedeFF'}/>
        </linearGradient>
        <linearGradient id={shine} x1="1" y1=".2" x2=".15" y2="1">
          <stop stopColor="white" stopOpacity=".86"/><stop offset="1" stopColor="white" stopOpacity="0"/>
        </linearGradient>
      </defs>
      <g transform={'translate('+d+' 0)'} opacity={dark?.38:.69}>
        <path d="M-190 345 602 -119H222L-190 122Z" fill={'url(#'+edge+')'} opacity=".55"/>
        <path d="M-180 363 650 -124" stroke={'url(#'+shine+')'} strokeWidth="3"/>
        <path d="M410 1214 2090 228 2090 636 1110 1214Z" fill={'url(#'+face+')'}/>
        <path d="M440 1196 2110 218" stroke={'url(#'+shine+')'} strokeWidth="3"/>
        <path d="M770 1216 2090 442V725L1246 1216Z" fill={'url(#'+edge+')'}/>
        <path d="M1320 1216 2090 764V1113Z" fill={'url(#'+face+')'}/>
      </g>
      <g opacity={side?.34:.17} transform={'translate('+(-d*.6)+' 0)'}>
        {Array.from({length:18},(_,i)=><path key={i} d={'M'+(920+i*22)+' 1200 l1240 -728'} stroke={dark?'#548bff':'#95b3ef'} strokeWidth="1.3"/>)}
      </g>
    </svg>
  </div>;
}
