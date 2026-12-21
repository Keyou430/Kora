import {AlarmClock, BadgeCheck, BookOpen, Boxes, BriefcaseBusiness, Building2, ChartColumn, Check, CheckCheck, ChevronRight, CircleUser, ClipboardList, Database, FileBadge, FileCheck, FileText, FolderKanban, GraduationCap, Heart, Landmark, Layers, MessagesSquare, Network, Package, Search, ShieldCheck, Store, Users, Wallet, Wrench} from 'lucide-react';
import {colors as c, examples as e, systems} from '../config';
import {ramp,settle,typeIn,type State} from '../motion';
import {Action,Avatar,Box,Field,Heading,IconTile,Note,Paper,Reveal,Row,Tag} from '../components/Ui';

export function Organization(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading title={['组织架构','授权管理','授权管理','运营分析 · 本部门'][step]}
      icon={step===0?Network:step===3?ChartColumn:ShieldCheck}
      sub={['部门、职位和成员归属','管理员 admin　·　选择角色 manager','管理员 admin　·　选择角色 manager','切换到成员陈昕的视角　·　manager'][step]}/>
    {step===0?<><Box x={47} y={158} w={437} h={413} style={{background:c.mist,borderRadius:17,padding:29}}>
      <div className="flexrow"><Building2 color={c.blue}/><b>华东分公司</b></div>
      {['项目部','行政部','财务部'].map((v,i)=><div key={v} className="flexrow mt-6" style={{padding:'13px 18px',marginLeft:26,borderLeft:'2px solid '+c.line,background:i?'transparent':c.soft,color:i?c.muted:c.blue}}>
        <ChevronRight/>{v}</div>)}
    </Box>
    <Box x={552} y={183} className="flexrow"><Avatar name={e.person} size={75}/><h2>{e.person}</h2><Tag>项目部</Tag></Box>
    <Box x={557} y={314}>职位　　　项目助理</Box><Box x={557} y={389}>直属主管　陈昕</Box></>:
    step<3?<><Box x={55} y={150}><h3>数据范围</h3></Box>
      {['组织（本组织）','部门','个人','拒绝'].map((v,i)=><Box key={v} x={[54,536,774,993][i]} y={253} w={i===0?444:208} h={62}
        className="flex items-center justify-center" style={{border:'2px solid '+(step===2&&i===1?c.blue:c.line),color:step===2&&i===1?c.blue:c.muted,background:step===2&&i===1?c.soft:c.paper,borderRadius:12}}>
        {v}{step===2&&i===1&&<Check className="ml-4"/>}</Box>)}
      <Field label="搜索权限" x={54} y={370} w={658} value={typeIn('projects:read',step===2?40:elapsed,18)} icon={Search}/>
      <Box x={59} y={521} className="flexrow"><BadgeCheck color={c.blue}/>projects:read　<small>Read scoped projects</small></Box>
    </>:<Reveal t={elapsed}>
      <Box x={59} y={185} className="flexrow"><IconTile icon={Users} size={72}/><h2>项目部</h2><Tag>部门</Tag></Box>
      {['办理中','已办结','节点超时'].map((v,i)=><Paper x={58+i*392} y={317} w={364} h={189} key={v} style={{padding:30,background:c.mist}}>
        <div className="muted">{v}</div><div className="kpi mt-4">{[6,18,1][i]}</div>
      </Paper>)}
    </Reveal>}
    <Action state={s} ghost={step<2} width={step===0?156:step===1?209:undefined}/>
  </>;
}

export function Workflow(s:State) {
  const {step,elapsed}=s;
  const joined=step===4;
  return <>
    {step<2?<Paper w={1280} h={640} lift>
      <Heading icon={Network} title="流程模板" sub="用印申请　/　适用范围　华东分公司"/>
      <Box x={53} y={167} w={548} h={411} style={{padding:29,background:c.mist,borderRadius:17}}>
        <h3>审批节点</h3>
        {['主管审批','法务复核','行政复核'].map((v,i)=><div key={v} className="flexrow" style={{marginTop:30}}>
          <IconTile icon={i===0?CircleUser:Users} size={48}/><b>{v}</b>{i>0&&<Tag>并行组 · 用印</Tag>}</div>)}
      </Box>
      <Box x={664} y={172}><h3>试算路径</h3><div className="muted mt-7">试算申请人　林悦</div></Box>
      {step===0?<Box x={668} y={318} w={484} className="muted" style={{lineHeight:1.75}}>试算只预览匹配路径和办理人，不创建正式单据。</Box>:
        <Reveal t={elapsed}><Box x={666} y={309}><p>主管审批　　陈昕</p><p style={{marginTop:20,color:c.blue}}>并行审批 · 用印　　李楠、周航</p></Box></Reveal>}
    </Paper>:<>
      <Box x={26} y={16} className="flexrow" style={{color:'white'}}><FileCheck size={36}/><h2>另看已提交的用印申请　/　会签进度示意</h2></Box>
      <svg viewBox="0 0 1280 640" width={1280} height={640} className="absolute inset-0" fill="none" strokeWidth={5} strokeLinecap="round">
        {['M282 337H339Q379 337 379 298V201Q379 164 420 164H492','M282 337H339Q379 337 379 375V457Q379 496 420 496H492',
          'M811 164H866Q913 164 913 211V297Q913 337 953 337H1024','M811 496H866Q913 496 913 449V377Q913 337 953 337H1024'].map((d,i)=>
          <g key={i}><path d={d} stroke="#5072b3"/><path d={d} pathLength="1" strokeDasharray="1" strokeDashoffset={1-(i<2?(step===2?ramp(elapsed,0,16):1):i===2?(step===3?ramp(elapsed,0,17):joined?1:0):joined?ramp(elapsed,0,17):0)} stroke="#6dedcb"/></g>)}
      </svg>
      {[['主管审批','陈昕'],['法务复核','李楠'],['行政复核','周航'],['用印申请','']].map(([name,person],i)=>{
        const done=i===0||i===1&&step>=3||i>=2&&joined;
        const middle=i===1||i===2;
        return <Paper key={name} x={[14,481,481,997][i]} y={[245,69,382,245][i]} w={middle?323:270} h={middle?191:184} style={{textAlign:'center',paddingTop:25,
          background:done?'#ecfff9':'white',opacity:i===3&&!joined?.63:1}}>
          <h3>{name}</h3><div className="tiny mt-2">{person||'会签结果'}</div>
          {(!middle||i!==step-1)&&<div style={{marginTop:15}}><Tag tone={done?'good':'quiet'}>{done?'已通过':'待办理'}</Tag></div>}
        </Paper>;
      })}
    </>}
    <Action state={s}/>
  </>;
}

export function Monitor(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading title="流程监控" icon={AlarmClock} sub={'活动节点 · '+(step===0?'3':'1　·　仅看超时')}/>
    <Box x={973} y={44} className="flexrow" style={{color:step?c.blue:c.muted}}><span style={{width:25,height:25,border:'2px solid currentColor',borderRadius:5}}>{step>0&&<Check size={21}/>}</span>只看超时</Box>
    <Row y={166} title="通用申请 · 主管审批" icon={ClipboardList} highlight
      detail={'办理人　'+(step===3?'周航':'陈昕')+'　　截止　04 月 26 日 10:30'} end={<Tag tone="warm">已超时</Tag>}/>
    {step<2&&<>{step===0?<>
      <Row y={291} title="项目交接 · 接收确认" icon={FolderKanban} detail="办理人　周航　　截止　04 月 27 日 16:00" end={<Tag>办理中</Tag>}/>
      <Row y={411} title="人事证明 · 主管审批" icon={FileBadge} detail="办理人　李楠　　截止　04 月 28 日 10:00" end={<Tag>办理中</Tag>}/>
    </>:<Box x={62} y={346}>单人审批 · 模板已指定代理人 · 当前管理员有改派权限</Box>}</>}
    {step===2&&<Reveal t={elapsed}><Box x={56} y={295}><h3>委托给模板代理人 #108</h3></Box>
      <Field x={57} y={391} w={760} active label="委托原因" value={typeIn(e.acting,elapsed,36)}/></Reveal>}
    {step===3&&<Reveal t={elapsed}><Note y={350}>已委托给模板代理人　周航　·　原截止时间保留</Note></Reveal>}
    <Action state={s} ghost={step===0}/>
  </>;
}
const icons=[ClipboardList,CheckCheck,Users,BriefcaseBusiness,GraduationCap,Heart,Store,Boxes,MessagesSquare,Package,Wallet,Layers,Building2,Wrench,Database,Landmark];
export function Systems(s:State) {
  const {step,elapsed}=s;
  return <>
    {step===0?<>{systems.map((name,i)=>{
      const p=settle(s.f-[0,4,7,9][Math.floor(i/4)],19);
      return <Paper x={10+i%4*318} y={32+Math.floor(i/4)*150} w={302} h={132} key={name} style={{opacity:p,
        border:'2px solid '+(i===2?c.blue:'white'),borderRadius:19,transform:'translateY('+(1-p)*17+'px)',boxShadow:'0 12px 22px #1848960c'}}>
        <Box x={22} y={15} className="flexrow"><IconTile icon={icons[i]} size={52} color={[c.blue,c.iris,c.good,c.blue][i%4]} bg={[c.soft,'#efedff',c.goodBg,c.soft][i%4]}/><b>{name}</b></Box>
        <Box x={0} w={302} y={85} style={{fontSize:21,color:c.blue,textAlign:'center'}}>打开工作台</Box>
      </Paper>;
    })}</>:<Paper lift w={1280} h={640}>
      <Heading title={step===1?'HR 人事 · 只读工作台':'会话'} icon={step===1?Users:MessagesSquare} sub="华东分公司 · 林悦"/>
      {step===1?<><Box x={64} y={204}><div className="muted">可见业务单据</div><div style={{fontSize:101,fontWeight:700,color:c.blue,lineHeight:1.25}}>6 <small>单</small></div><small>含本人草稿，最多显示最近 5 条</small></Box>
        <Box x={64} y={510} className="muted">在会话中输入 <b style={{color:c.blue}}>{e.hrQuery}</b> 可查看当前可见的记录数量。</Box>
        {['入职登记','人事证明','调岗申请','转正申请','人事证明'].map((name,i)=><Box key={i} x={634} y={118+i*66} w={537} h={63} className="flex items-center justify-between line"><b>{name}</b><Tag tone={i===1?'blue':'good'}>{i===1?'审批中':'已办结'}</Tag></Box>)}</>:
       <><Box x={845} y={142} w={359} h={72} className="grid place-items-center" style={{borderRadius:17,background:c.blue,color:'white',opacity:step===3?1:0}}>{e.hrQuery}</Box>
         {step===3&&<Reveal t={elapsed}><Box x={58} y={254} w={998} className="flexrow"><IconTile icon={BookOpen} size={67}/>
           <div style={{background:c.soft,padding:26,borderRadius:16}}><b>HR 人事 · 业务单据 <span style={{color:c.blue,fontSize:37}}>6</span>（含本人草稿）。</b>
             <p style={{marginTop:14,fontSize:22}}>当前展示的记录包括工作项 2，项目 1，知识条目 3，同步记录 0。</p></div></Box></Reveal>}
         <Field x={58} y={485} w={873} active={step===2} value={step===2?typeIn(e.hrQuery,elapsed,31):''}/></>}
    </Paper>}
    <Action state={s} ghost={step<2} width={step<2?156:undefined}/>
  </>;
}
