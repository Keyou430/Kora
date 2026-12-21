import type {PropsWithChildren} from 'react';
import {Bell, BookOpenText, Bot, Boxes, CalendarDays, ChartNoAxesCombined, ChevronDown, ClipboardCheck, FilePenLine, FolderKanban, LayoutDashboard, MessagesSquare, Network, Search, ShieldCheck} from 'lucide-react';
import {actors, brand, colors as c, examples as e, nav} from '../config';
import {ramp, settle, typeIn, type State} from '../motion';
import {Backdrop, Brand} from './Brand';
import {CameraZoom} from './CameraZoom';
import {FakeCursor} from './FakeCursor';
import {ValueCallout} from './ValueCallout';
import {Avatar, Box, Paper} from './Ui';

const icons = [LayoutDashboard,ClipboardCheck,FilePenLine,Bell,Boxes,FolderKanban,CalendarDays,ChartNoAxesCombined,BookOpenText,Bot,MessagesSquare,Network,Boxes,ShieldCheck];
function Desktop({state:s}: {state:State}) {
  const active = Math.max(0,nav.indexOf(s.view));
  const home = s.shot.id===2;
  const person = actors[s.shot.id]?.[s.step] ?? e.person;
  const searching=home&&s.step===3;
  return <Paper x={-204} y={-78} w={1508} h={738} lift style={{overflow:'hidden',background:c.mist,borderRadius:20}}>
    <div className="flexrow bg-white" style={{height:75,padding:'0 27px',borderBottom:'1px solid '+c.line}}>
      <div style={{width:185}}><Brand size={29}/></div>
      <b style={{fontSize:21}}>{e.company[home&&s.step===0?0:1]}</b><ChevronDown size={20} color={c.muted}/>
      <div className="flex-1"/>
      <div className="flexrow muted" style={{border:'1px solid '+(searching?c.blue:c.line),background:c.mist,padding:'9px 15px',borderRadius:10,fontSize:18,width:370}}><Search size={20}/>{searching?typeIn(e.person,s.elapsed,8):'搜索申请编号或申请人'}<span style={{marginLeft:'auto'}}>{searching?'搜索':'Ctrl K'}</span></div>
      <Avatar name={person} size={41}/><b style={{fontSize:19}}>{person}</b>
    </div>
    <div style={{width:184,background:'white',padding:'13px 11px',height:663,borderRight:'1px solid '+c.line}}>
      {nav.map((name,i)=>{
        // 示例中的李楠为平台管理员。经理和普通成员均没有授权管理入口。
        if(name==='授权管理'&&person!=='李楠') return null;
        const Icon=icons[i];
        return <div key={name} className="flexrow whitespace-nowrap" style={{height:42,gap:10,marginTop:[4,8,11].includes(i)?9:0,padding:'0 12px',
          color:active===i?c.blue:c.muted,background:active===i?c.soft:'transparent',fontSize:19,borderRadius:9,fontWeight:active===i?700:500}}>
          <Icon size={21} strokeWidth={1.9}/>{name}
        </div>;
      })}
    </div>
  </Paper>;
}
const placement = {
  desk: {x:391,y:319,k:1.035}, side:{x:681,y:244,k:.907}, stage:{x:240,y:267,k:1.125},
  ink:{x:240,y:267,k:1.125}, cover:{x:0,y:0,k:1},
};
export function Stage({state:s,children}: PropsWithChildren<{state:State}>) {
  const {shot,f}=s, side=shot.layout==='side', desk=shot.layout==='desk', dark=shot.layout==='ink';
  const {x,y,k}=placement[shot.layout];
  const enter=settle(f,24);
  const title=settle(f,22);
  const ink=dark?'white':c.ink;
  const sourceLabel=shot.id===8?e.model:shot.id===10?'已配置模型与审核模板 · 示例数据':
    shot.id===21?'入口按组织配置与权限显示 · 示例数据':
    shot.id===14?'台账派工模式 · 示例数据':
    [6,7,11,12,13,15,16,19,20].includes(shot.id)?'示例流程已配置 · 示例数据':brand.sample;
  const headW=side?565:1710;
  return <>
    <Backdrop f={f} dark={dark} side={side}/>
    <Box x={104} y={52}><Brand size={34} light={dark}/></Box>
    <Box x={1150} y={58} w={664} className="flex items-center justify-end gap-5" style={{fontSize:23,color:dark?'#d7e6ff':c.muted}}>
      <span>{shot.group}</span><span style={{height:18,width:1,background:dark?'#8ca1d9':'#b5c4dc'}}/><b style={{color:ink}}>{shot.name}</b>
    </Box>
    <Box x={105} y={side?336:desk?111:115} w={headW} style={{color:ink,
      textAlign:side?'left':'center',fontSize:side?(shot.headline.split('\n').some(line=>line.length>=8)?56:65):desk?55:61,fontWeight:700,letterSpacing:side?-2.8:-1.8,
      whiteSpace:'pre',lineHeight:side?1.34:1.28,opacity:ramp(f,0,10),transform:'translateY('+(1-title)*18+'px)'}}>
      {shot.headline}
    </Box>
    {side&&<Box x={110} y={559} className="flexrow" style={{color:c.blue,fontSize:28,fontWeight:600}}>
      <span style={{width:37,height:4,background:c.blue}}/>{s.view}
    </Box>}
    <Box x={x} y={y} w={1280} h={640} className="ui" style={{
      transform:'translateY('+(1-enter)*31+'px) scale('+(k*(.983+.017*enter))+')',transformOrigin:'top left'}}>
      <CameraZoom state={s}>
        {desk&&<Desktop state={s}/>}
        {side && <><Paper x={22} y={-39} w={1229} h={625} style={{background:'#d5e4ff',transform:'rotate(3deg)'}}/>
          <Paper x={7} y={-15} w={1247} h={630} style={{background:'#f1f6ff',transform:'rotate(1.4deg)'}}/></>}
        {(desk||side)&&<Paper w={1280} h={640} lift={side}/>}
        {children}
        <FakeCursor {...s}/>
      </CameraZoom>
    </Box>
    <Box x={107} y={desk?1041:1006} className="flexrow" style={{fontSize:20,color:dark?'#b6c9f4':'#61728e'}}>
      {sourceLabel}
    </Box>
    <ValueCallout {...s}/>
  </>;
}
