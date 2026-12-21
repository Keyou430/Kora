import {Bell, CalendarCheck, CalendarDays, Check, CheckCircle2, ChevronRight, CircleDashed, ClipboardCheck, Clock3, FileCheck2, FileText, FolderKanban, ListTodo, MailOpen, MessageSquareText, PackageCheck, Search, Send, Stamp, Users, Wrench} from 'lucide-react';
import {catalog,colors as c,examples as e} from '../config';
import {settle,typeIn,type State} from '../motion';
import {Action,Avatar,Box,Field,Heading,IconTile,Note,Paper,Reveal,Row,Steps,Tag} from '../components/Ui';
import {Artwork} from '../components/Artwork';

export function Portal(s:State) {
  const {step,elapsed}=s;
  const own=step>=2;
  const rows=step===0?['总部展厅 · 设备清单','申请人事证明','季度培训报名']:own?['林悦的考勤补签','林悦的资产借用','林悦的费用报销']:['确认展台图纸交接','核对展会物料','确认设备进场时间'];
  return <>
    <Box x={41} y={38}><h2>工作台</h2></Box>
    <Box x={35} y={142} w={706} h={70} className="flex items-center gap-3 line">
      {['待我处理','我发起的','已办理'].map((v,i)=><span key={v} style={{padding:'12px 35px',fontWeight:650,background:i===Number(own)?c.soft:'white',color:i===Number(own)?c.blue:c.muted,borderRadius:9}}>{v}</span>)}
    </Box>
    <Reveal t={elapsed}>
      {rows.map((v,i)=><Row key={v} x={36} y={230+i*111} w={705} icon={[ClipboardCheck,ListTodo,Clock3][i]} title={v} detail={['今天　09:20','今天　08:54','昨天　17:20'][i]}
        end={<Tag tone={i===2?'good':i===0?'warm':'blue'}>{own?['审批中','已通过','已通过'][i]:['项目交接','工作项','提醒'][i]}</Tag>}/>)}
    </Reveal>
    <Box x={788} y={151} w={457}>
      <h3>常用服务</h3>
      <div className="grid grid-cols-2 gap-3 mt-5">{['考勤打卡','费用报销','人事证明','用印申请','设备报修','资产借用'].map((label,i)=>{
        const Icon=[CalendarCheck,FileCheck2,Users,Stamp,Wrench,PackageCheck][i];
        return <div key={label} className="flexrow" style={{padding:'15px',background:c.mist,fontSize:22,borderRadius:12}}><Icon size={25} color={c.blue}/>{label}</div>;
      })}</div>
      <h3 className="mt-9">企业公告</h3>
      <div className="flexrow mt-5" style={{fontSize:22}}><Bell size={24} color={c.blue}/>{step===0?'总部展厅开放安排':'华东展会筹备会议安排'}</div>
    </Box>
    {step===1&&elapsed<13&&<Paper x={12} y={12} w={1256} h={616} className="grid place-items-center">正在切换身份…</Paper>}
    {step===3&&<Reveal t={elapsed-11}>
      <Paper x={452} y={5} w={692} h={393} lift>
        <Box x={33} y={28}><b>匹配的申请 · 最多 20 条</b></Box>
        {rows.map((v,i)=><Row key={v} x={27} y={78+i*90} w={625} title={v} end={<Tag>{i?'已通过':'审批中'}</Tag>}/>)}
      </Paper>
    </Reveal>}
    <Action state={s} ghost width={[235,170,344][step]}/>
  </>;
}

export function Applications(s:State) {
  const {step,elapsed}=s;
  return <>
    {step<2?<><Heading title="发起申请" icon={FileText}/>
      {step===0&&<Field x={821} y={31} w={448} icon={Search} value="搜索申请名称或分类"/>}
      {step===0?catalog.map(([title,...items],i)=><Reveal key={title} t={s.f-[0,3,5,7,8,9][i]}>
        <Box x={47+i%3*406} y={140+Math.floor(i/3)*221} w={370}>
          <h3 style={{color:c.blue}}>{title}</h3>
          <div className="grid grid-cols-2 gap-2 mt-3">{items.map(item=><div key={item} className="flex items-center justify-between" style={{background:c.mist,padding:'14px 12px',fontSize:21,borderRadius:10}}>
            {item}<ChevronRight size={19} color={c.muted}/></div>)}</div>
        </Box></Reveal>):
        <Reveal t={elapsed}><Field x={622} y={33} w={593} active icon={Search} value={typeIn('补签',elapsed,10)}/>
          <Box x={49} y={141}><h3>日常办公</h3></Box>
          <Box x={51} y={206} w={398} h={103} className="flexrow" style={{padding:22,background:c.soft,borderRadius:15}}><IconTile icon={CalendarCheck}/></Box>
        </Reveal>}
    </>:step===2?<Reveal t={elapsed}>
      <Heading title="考勤补签" icon={CalendarDays}/>
      <Field label="补签日期" value="2027-04-22" x={55} y={162} w={539}/>
      <Field label="打卡类型" value="上班" x={660} y={162} w={553}/>
      <Field label="打卡时间" value="08:52" x={55} y={316} w={539}/>
      <Field label="申请事由" value="外出布展，补录考勤" x={660} y={316} w={553}/>
    </Reveal>:<Reveal t={elapsed}>
      <Heading title="我的考勤" icon={CalendarCheck} sub="审批通过后 · 最近记录"/>
      <Row y={173} title="04 月 22 日　08:52" detail="上班" end={<Tag tone="good">补签</Tag>} highlight/>
      <Row y={269} title="04 月 21 日　18:02" detail="下班" end={<Tag>打卡</Tag>}/>
      <Row y={365} title="04 月 21 日　08:55" detail="上班" end={<Tag>打卡</Tag>}/>
      <Note>补签已通过，考勤记录已更新</Note>
    </Reveal>}
    <Action state={s} ghost={step===0} width={step===0?448:undefined}/>
  </>;
}

function Phone({people}:{people:boolean}) {
  return <Box x={797} y={-47} w={402} h={736} style={{border:'10px solid #142442',background:c.mist,borderRadius:56,boxShadow:'0 25px 46px #0d316733',overflow:'hidden'}}>
    <div className="flex justify-center"><div style={{width:124,height:23,borderRadius:'0 0 18px 18px',background:'#142442'}}/></div>
    <Box x={27} y={62}><h2>{people?'人事变动':'阅读回执'}</h2></Box>
    {(people?['林悦 · 入职登记','陈昕 · 转正申请','周航 · 调岗申请','李斌 · 离职申请']:['成员 #105','成员 #108','成员 #112','成员 #117']).map((v,i)=>
      <Paper key={v} x={22} y={135+i*127} w={338} h={111} style={{padding:'16px 20px',borderRadius:16}}>
        <div style={{fontSize:22,fontWeight:650}}>{v}</div>
        <div className="mt-2 flex items-center justify-between"><span style={{fontSize:20,color:i<3||people?c.good:c.amber}}>{people?'已归档':i<3?'已读':'未读'}</span>
        <small>{people?'04 月 '+(26-i)+' 日':i<3?'09:'+(36-i*3):'—'}</small></div>
      </Paper>)}
    <Box x={129} y={692} w={126} h={6} style={{background:c.ink,borderRadius:5}}/>
  </Box>;
}
export {Phone};

export function Inbox(s:State) {
  const {step,elapsed}=s;
  return <>
    {step<2?<><Heading icon={ClipboardCheck} title="待办中心" sub="主管 · 待审批"/>
      {['林悦的通用申请','展台图纸交接','客户资料校对'].map((v,i)=><Row key={v} y={193+i*110} title={v} detail={['待审批','项目交接','工作项'][i]} icon={[FileText,FolderKanban,ListTodo][i]} highlight={!i}/>)}
      {step===1&&<><Box w={1280} h={640} style={{background:'#07163435',borderRadius:22}}/>
        <Paper x={579+(1-settle(elapsed,17))*110} w={701} h={640} style={{padding:47,boxShadow:'-15px 0 55px #0a275c16'}}>
          <h2>审批详情</h2><div className="mt-9 flexrow"><Avatar name={e.person}/><b>林悦的通用申请</b><Tag>审批中</Tag></div>
          <p className="tiny" style={{marginTop:29}}>HX20270426-…0152</p><hr style={{margin:'24px 0'}}/>
          <h3>办公用品</h3><div className="mt-4 muted">展会筹备，领用打印纸。</div>
          <Field label="审批意见" x={44} y={385} w={605} value="同意申请"/>
        </Paper></>}
    </>:<Reveal t={elapsed}><Heading title="消息中心" sub="管理员 · 我发送的通知" icon={MailOpen}/>
      <Box x={55} y={187} w={658}>
        <div className="flexrow"><IconTile icon={Send}/><b>展会现场协调会</b></div>
        <div className="muted mt-5">关联单据 #215　04 月 26 日　09:00</div>
        <div style={{marginTop:58,fontSize:53,fontWeight:700,color:c.blue}}>3 / 4 <span style={{fontSize:26,color:c.muted}}>人已读</span></div>
        <div style={{width:567,height:13,background:c.soft,marginTop:22,borderRadius:20}}><div style={{width:'75%',height:13,background:c.blue,borderRadius:20}}/></div>
      </Box>
      {step===3 && <Phone people={false}/>}
    </Reveal>}
    <Action state={s}/>
  </>;
}
export function Reminders(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading icon={step===0?ListTodo:step===1?CalendarDays:ClipboardCheck} title={['任务与进度','提醒与日程','待办中心','待办中心'][step]} sub={['华东展会','站内提醒','提醒','提醒'][step]}/>
    <Reveal t={elapsed}>
      <Box x={65} y={170} w={271} h={284} style={{border:'1px solid #cedeef',borderRadius:22,background:'white',boxShadow:'0 16px 44px #173a7919',overflow:'hidden',textAlign:'center'}}>
        <div style={{background:step===3?c.good:c.blue,color:'white',padding:14,fontWeight:600}}>四月</div>
        <div style={{fontSize:98,fontWeight:700,letterSpacing:-3}}>26</div><div className="muted">星期一</div>
      </Box>
      <Box x={409} y={187} w={806}>
        <div className="flexrow">{step===3?<Tag tone="good">已完成</Tag>:<Tag>{step===0?'工作项':'提醒'}</Tag>}</div>
        <h2 style={{fontSize:40,marginTop:25}}>{step>0?'督办：':''}{e.task}</h2>
        <div className="flexrow muted mt-5"><Clock3 size={27}/>04 月 26 日　16:30</div>
      </Box>
      {step===3&&<Note>跟进提醒已完成</Note>}
    </Reveal>
    <Action state={s} subtle={step===1}/>
  </>;
}
export function Handover(s:State) {
  const {step,elapsed}=s;
  return <>
    {step===0?<Paper w={1280} h={640} lift>
      <Heading icon={FolderKanban} title={e.project} sub="任务与进度"/>
      <Box x={111} y={149}><Artwork kind="plan" size={367}/></Box>
      <Field label="任务名称" value={e.handover} x={558} y={158} w={617}/>
      <Field label="截止时间" value="2027-04-27　16:00" icon={CalendarDays} x={558} y={315} w={617}/>
    </Paper>:<>
      <Box x={93} y={25} className="flexrow"><IconTile icon={FolderKanban}/><h2>{e.project}　/　{e.handover}</h2></Box>
      <Box x={1095} y={35}><Tag tone={step===4?'good':'blue'}>{step===4?'已验收':'办理中'}</Tag></Box>
      {['交付','接收确认','验收'].map((name,i)=>{
        const done=step>i+1,active=step===i+1;
        return <Paper key={name} x={78+i*388.5} y={123} w={350} h={463} lift={active} style={{textAlign:'center',border:'2px solid '+(active?c.blue:'white'),paddingTop:52,transform:'translateY('+(active?-10*settle(elapsed):0)+'px)'}}>
          <div className="flex justify-center"><Avatar name={['周航','林悦','陈昕'][i]} i={i} size={88}/></div>
          <h2 style={{fontSize:35,marginTop:28}}>{name}</h2><div className="muted mt-3">{['周航','林悦','陈昕'][i]}</div>
          {!active&&<div className="flex justify-center mt-12">{done?<CheckCircle2 size={47} color={c.good}/>:<CircleDashed size={46} color="#c6d0e2"/>}</div>}
        </Paper>;
      })}
    </>}
    <Action state={s}/>
  </>;
}
export function Supervision(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading icon={ClipboardCheck} title={step===0||step===4?'督办跟踪':'督办任务 · 申请详情'} sub={['发起人','发起人 · 待反馈','执行人','验收人','已归档'][step]+'　·　HX20270425-…0326'}/>
    <Box x={56} y={169} w={1165} className="line" style={{height:133}}>
      <h2>{e.audit}</h2><div className="flexrow muted mt-3"><CalendarDays size={23}/>截止　2027-04-28</div>
    </Box>
    <Steps names={['审批','任务反馈','督办验收','归档']} y={337} done={step<3?1:step===3?2:4}/>
    {step===0?<Row y={446} title="展前物料清点" detail="督办跟踪　·　可查看办理详情" icon={MessageSquareText} end={<Tag tone="warm">办理中</Tag>}/>:
      step===1?<Row y={446} title="等待执行人反馈" detail="同一任务每天最多手动催办一次" icon={MessageSquareText}/>:step===4?
      <Reveal t={elapsed}><Note y={448}>已核对物料清单　　归档时间　04 月 26 日　15:42</Note></Reveal>:
      <Field label={step===2?'交付反馈（必填）':'办理反馈'} x={57} y={467} w={719} value={typeIn('已核对物料清单',step===2?elapsed:50)} active={step===2}/>}
    <Action state={s} subtle={step===0}/>
  </>;
}
