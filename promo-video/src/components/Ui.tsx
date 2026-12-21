import type {CSSProperties, PropsWithChildren, ReactNode} from 'react';
import {Check, ChevronRight, type LucideIcon} from 'lucide-react';
import {colors as c, motion} from '../config';
import {ramp, settle, type State} from '../motion';
type Rect = {x?:number;y?:number;w?:number;h?:number;style?:CSSProperties;className?:string};
export function Box({x=0,y=0,w,h,style,className,children}:PropsWithChildren<Rect>) {
  return <div className={className} style={{position:'absolute',left:x,top:y,width:w,height:h,...style}}>{children}</div>;
}
export function Paper({lift=false,className='',...rest}:PropsWithChildren<Rect & {lift?:boolean}>) {
  return <Box className={'panel '+(lift?'floating ':'')+className} {...rest}/>;
}
export function Reveal({t,children,y=18}:{t:number;children:ReactNode;y?:number}) {
  const p=settle(t,20);
  return <div className="absolute inset-0" style={{opacity:ramp(t,0,7),transform:'translateY('+(1-p)*y+'px)'}}>{children}</div>;
}
export function Tag({tone='blue',children}:PropsWithChildren<{tone?:'blue'|'good'|'warm'|'quiet'}>) {
  const [color,background]={blue:[c.blue,c.soft],good:[c.good,c.goodBg],warm:[c.amber,c.warm],quiet:[c.muted,c.mist]}[tone];
  return <span className="tag" style={{color,background}}>{children}</span>;
}
export function IconTile({icon:Icon,size=54,color=c.blue,bg=c.soft}:{icon:LucideIcon;size?:number;color?:string;bg?:string}) {
  return <span className="grid place-items-center shrink-0" style={{width:size,height:size,background:bg,color,borderRadius:size*.26}}>
    <Icon size={size*.54} strokeWidth={1.85}/>
  </span>;
}
export function Field({label,value,active=false,x,y,w=500,icon:Icon}:{label?:string;value:ReactNode;active?:boolean;x:number;y:number;w?:number;icon?:LucideIcon}) {
  return <Box x={x} y={y} w={w}>
    {label && <div className="tiny mb-2">{label}</div>}
    <div className={'entry '+(active?'active':'')}>{Icon&&<Icon size={25} color={c.muted}/>}{value}
      {active && <i style={{height:25,width:2,marginLeft:-8,background:c.blue}}/>}
    </div>
  </Box>;
}
export function Heading({icon,title,sub,x=42,y=37}:{icon:LucideIcon;title:string;sub?:string;x?:number;y?:number}) {
  return <Box x={x} y={y} className="flexrow"><IconTile icon={icon} size={sub?64:52}/>
    <div><h2>{title}</h2>{sub && <div className="tiny mt-1">{sub}</div>}</div></Box>;
}
export function Row({x=44,y,w=1190,icon:Icon,title,detail,end,highlight=false}:{
  x?:number;y:number;w?:number;icon?:LucideIcon;title:string;detail?:string;end?:ReactNode;highlight?:boolean}) {
  return <Box x={x} y={y} w={w} h={88} className="flex items-center gap-5 line" style={{padding:'0 16px',background:highlight?c.soft:undefined,borderRadius:highlight?12:0}}>
    {Icon&&<IconTile icon={Icon} size={49}/>}<div className="flex-1"><b>{title}</b>{detail && <div className="tiny mt-1">{detail}</div>}</div>{end}
  </Box>;
}
export function Steps({names,done,x=60,y,w=1160}:{names:string[];done:number;x?:number;y:number;w?:number}) {
  return <Box x={x} y={y} w={w} className="flex items-center justify-between">
    {names.map((name,i)=><div key={name} className="flexrow" style={{gap:10}}>
      <span className="rounded-full grid place-items-center" style={{background:done>i?c.good:done===i?c.blue:c.ice,color:i<=done?'white':c.muted,width:37,height:37,fontSize:20}}>
        {done>i?<Check size={22}/>:i+1}</span>
      <b style={{fontSize:23,color:done>=i?c.ink:c.muted}}>{name}</b>
      {i<names.length-1&&<ChevronRight size={24} color="#acbad1"/>}
    </div>)}
  </Box>;
}
export function Action({state, subtle=false, ghost=false, width}:{state:State;subtle?:boolean;ghost?:boolean;width?:number}) {
  const {shot,step,f,elapsed}=state;
  const cue=shot.cues[step];
  if(!cue) return null;
  const hover=ramp(f,cue.f-motion.hover-3,5);
  const push=cue.hoverOnly?0:ramp(f,cue.f-3,3)*(1-ramp(f,cue.f,4));
  const w=width ?? Math.max(146, cue.label.length*25+56);
  return <Box x={cue.x-w/2} y={cue.y-31} w={w} h={62} className="flex items-center justify-center whitespace-nowrap"
    style={{zIndex:13,opacity:ramp(elapsed,0,6),borderRadius:12,fontWeight:600,fontSize:24,
      color:ghost?'transparent':subtle?c.blue:'white',background:ghost?'transparent':subtle?c.soft:c.blue,
      boxShadow:'0 0 0 '+(hover*6)+'px #4b83ff35'+(!ghost&&!subtle?',0 5px 10px #123fa91a':''),
      transform:'scale('+(1+hover*.018-push*.066)+')',filter:'brightness('+(1+hover*.09)+')'}}>
    {cue.label}
  </Box>;
}
export function Note({children,x=52,y=506,w=1176}:PropsWithChildren<{x?:number;y?:number;w?:number}>) {
  return <Box x={x} y={y} w={w} h={76} className="flexrow" style={{background:c.goodBg,padding:'0 25px',borderRadius:14,color:c.good,fontWeight:650}}>
    <Check size={29} strokeWidth={2.5}/>{children}
  </Box>;
}
export function Avatar({name,i=0,size=53}:{name:string;i?:number;size?:number}) {
  const cols = [[c.soft,c.blue],[c.goodBg,c.good],[c.warm,c.amber],['#f0ebff',c.iris]][i%4];
  return <span className="rounded-full grid place-items-center shrink-0" style={{background:cols[0],color:cols[1],width:size,height:size,fontSize:size*.46,fontWeight:650}}>{name.slice(-1)}</span>;
}
