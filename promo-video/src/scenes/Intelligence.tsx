import {BookOpen, BookOpenCheck, Bot, CalendarDays, ClipboardList, FileText, FileSearch, ListChecks, NotebookPen, Search, Sparkles} from 'lucide-react';
import {colors as c, examples as e} from '../config';
import {ramp,typeIn,type State} from '../motion';
import {Action,Box,Field,Heading,IconTile,Note,Paper,Reveal,Row,Steps,Tag} from '../components/Ui';
import {Artwork} from '../components/Artwork';

export function Knowledge(s:State) {
  const {step,elapsed}=s;
  const search=step<2;
  return <>
    <Paper w={1280} h={640} style={{background:'linear-gradient(140deg,#fff,#f4f8ff)'}}>
      <Heading icon={search?BookOpen:Sparkles} title={search?'知识文档检索':'制度问答'}/>
      <Field x={46} y={search?144:155} w={search?789:641} icon={search?Search:Bot}
        value={typeIn(search?e.document:e.question, step%2===0?elapsed:60,25)} active={step%2===0}/>
      {step===0&&<>
        <Box x={74} y={300}><Artwork kind="book" size={290}/></Box>
        <Box x={435} y={306}><h3>可见文档</h3></Box>
        {['资料借阅制度','员工手册 · 行政服务','文档归档规范'].map((v,i)=>
          <Row key={v} x={420} y={352+i*75} w={775} title={v} icon={FileText}/>)}
      </>}
      {step===1&&<Reveal t={elapsed}>
        <Paper x={46} y={270} w={1188} h={173} style={{padding:'25px 30px',background:c.soft}}>
          <div className="flexrow"><IconTile icon={FileSearch} size={41}/><b>{e.document}</b></div>
          <p style={{marginTop:13,fontSize:27}}>{e.excerpt}</p>
          <p className="tiny" style={{marginTop:10}}>{e.source}</p>
        </Paper>
      </Reveal>}
      {step===2&&<Box x={55} y={352} className="flexrow"><IconTile icon={BookOpenCheck}/><b>等待检索引用</b><span className="muted">提交问题后返回制度依据</span></Box>}
      {step===3&&<Reveal t={elapsed}>
        <Box x={51} y={269} w={1166}>
          <div className="flexrow"><IconTile size={44} icon={Sparkles}/><b>AI 回答</b></div>
          <p style={{marginTop:15,fontSize:29}}>{typeIn(e.answer,elapsed,31)}{elapsed>31&&<b style={{color:c.blue}}>　#12</b>}</p>
        </Box>
        <Paper x={48} y={413} w={1184} h={170} style={{padding:28,borderLeft:'6px solid '+c.blue,background:c.soft,opacity:ramp(elapsed,12,13)}}>
          <div className="flexrow"><Tag>引用 #12</Tag><b>{e.document}</b><small>第二章 · 借阅登记</small></div>
          <p style={{marginTop:20}}>{e.excerpt}</p>
        </Paper>
      </Reveal>}
    </Paper>
    <Action state={s}/>
  </>;
}

export function Assistant(s:State) {
  const {step,elapsed,f}=s;
  // 进入新指令时正式页面会清空上一份简报，追问和预览复用同一个结果区。
  const briefing=step===0&&f<46;
  return <>
    <Heading icon={Bot} title="智能办理" sub="确认后才会提交"/>
    {briefing&&<Box x={900} y={47}><Tag>我的办公简报</Tag></Box>}
    <Reveal t={elapsed}>
      {step<2?<>{briefing?<Paper x={44} y={146} w={1190} h={164} className="grid grid-cols-3" style={{background:c.mist,padding:32}}>
        {[['我的待办','3 项'],['审批中','2 单'],['可报名的培训','项目协作实务']].map(([k,v],i)=>
          <div key={k} style={{borderLeft:i?'1px solid '+c.line:'none',paddingLeft:28}}>
            <small>{k}</small><div style={{fontWeight:700,fontSize:35,marginTop:12,color:i===0?c.blue:c.ink}}>{v}</div>
          </div>)}
      </Paper>:<Box x={52} y={184} w={1166}>
        <h2>年假申请</h2><div className="mt-5 muted">{step===0?'按顺序填写假别、起止日期和事由。':'已填写　年假　2027-05-06　2027-05-07。请补充事由。'}</div>
      </Box>}
      <Field label="办理指令" x={51} y={369} w={812} active={!briefing} value={briefing?'我的办公简报':step===0?typeIn(e.leave,f-46,33):typeIn(e.reason,elapsed-14,14)}/>
      <Box x={52} y={515} w={1166} className="muted">请假　/　费用报销　/　培训报名　/　通用申请</Box></>:
      <>
        <Paper x={44} y={152} w={1190} h={302} style={{padding:'35px 42px',background:c.soft}}>
          <div className="flexrow"><IconTile icon={CalendarDays} bg="white"/><h2>请假申请 · 请核对申请</h2></div>
          <div style={{fontSize:32,fontWeight:650,margin:'22px 0'}}>年假　2027-05-06 至 2027-05-07</div>
          <p>事由　{e.reason}</p><p style={{marginTop:17}}>流程　直属主管审批</p>
        </Paper>
        <Box x={53} y={529} className="muted">预览有效期 10 分钟。确认提交后进入审批。</Box>
      </>}
    </Reveal>
    <Action state={s}/>
  </>;
}

export function Reports(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading icon={step===4?FileSearch:NotebookPen} title={['报告生成与审核','报告任务草稿','报告任务','待办中心','报告复核'][step]}
      sub={step===4?'审核人 · 核对本次报告全文':step===3?'报告复核 · 生成后':'AI 办公助手'}/>
    <Reveal t={elapsed}>
      {step===0?<><Field x={59} y={195} label="报告目标" value={typeIn(e.report,elapsed,29)} active w={1157}/><Box x={59} y={372} className="muted">核对目标并确认草稿后才会创建任务。</Box></>:
       step===3?<Row y={300} title="展会筹备周报" detail="报告复核　·　待审核" icon={ClipboardList} highlight/>:
       step===4?<><Box x={59} y={155} w={1168} h={232} style={{padding:30,background:c.mist,borderRadius:16}}>
         <div className="flexrow"><b>本次报告全文</b><Tag tone="quiet">示例报告内容</Tag></div><h2 style={{marginTop:16}}>展会筹备周报</h2><p style={{marginTop:17,lineHeight:1.68}}>{e.reportText}</p>
       </Box>
       <Steps names={['报告复核','部门负责人批准']} done={0} x={65} y={426} w={750}/>
       <Box x={810} y={525} className="flexrow"><Tag tone="quiet">退回修改</Tag><Tag>通过</Tag></Box></>:
       <>
         <Box x={57} y={204} className="flexrow"><IconTile icon={step===1?FileText:ListChecks} size={79}/>
           <div><h2>{e.report}</h2><div className="muted mt-3">报告目标　{e.report}</div></div>
         </Box><Box x={60} y={339}><Tag>{step===1?'请核对任务目标':'已创建 · 可以运行'}</Tag></Box>
         <Box x={922} y={131}><Artwork kind="book" size={221}/></Box>
       </>}
    </Reveal>
    <Action state={s}/>
  </>;
}
