import {Banknote, Calculator, CheckCircle2, ClipboardCheck, Grip, Laptop, PackageCheck, ReceiptText, Star, Wrench} from 'lucide-react';
import {colors as c,examples as e} from '../config';
import {ramp,settle,typeIn,type State} from '../motion';
import {Action,Box,Field,Heading,Note,Paper,Reveal,Steps,Tag} from '../components/Ui';
import {Artwork} from '../components/Artwork';

export function Repairs(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading title="报修工单" icon={Wrench} sub={['管理员 · 待派工','维修人员 · 已派工','申请人 · 待评价','申请人 · 已评价'][step]}/>
    <Box x={98} y={156}><Artwork kind="projector" size={371}/></Box>
    <Box x={500} y={166} w={722}>
      <span className="muted">报修工单 #217</span><h2 style={{fontSize:36,marginTop:14}}>{e.repair}</h2>
      <div style={{marginTop:25}}><Tag tone={step===3?'good':'blue'}>{['待派工','已派工','待评价','已评价'][step]}</Tag></div>
    </Box>
    <Reveal t={elapsed}>
      {step===0?<Field x={500} y={372} label="维修人员" w={385} value="周航"/>:
       step===1?<Field x={500} y={350} label="处理结果" w={685} active value={typeIn('重新连接信号线，投影恢复正常。',elapsed)}/>:
       <>
         <Box x={500} y={359} className="muted">重新连接信号线，投影恢复正常。</Box>
         <Box x={501} y={452} className="flexrow" style={{gap:6}}>
           {Array.from({length:5},(_,i)=><Star key={i} size={42} color="#e6a22d" fill="#ffbc45" style={{transform:'scale('+settle(step===3?40:elapsed-i*2,12)+')'}}/>)}
         </Box>
         {step===3&&<Box x={510} y={532} className="flexrow" style={{color:c.good}}><CheckCircle2/>评价已提交</Box>}
       </>}
    </Reveal>
    <Action state={s}/>
  </>;
}

export function Assets(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading title="资产借还" icon={Laptop} sub={['资产管理员 · 发放','借用人 · 签收','借用人 · 归还','资产管理员 · 验收','归还验收后'][step]}/>
    <Box x={56} y={159}><Artwork kind="laptop" size={425}/></Box>
    <Box x={543} y={156} w={664}>
      <div className="tiny">资产名称　·　已登记资产</div>
      <h2 style={{marginTop:15,fontSize:45}}>{e.device}</h2>
      <div style={{marginTop:22}}><Tag tone={step===4?'good':'blue'}>{['待发放','待签收','本人借用中','待验收','可借用'][step]}</Tag></div>
    </Box>
    <Steps x={553} y={356} w={641} names={['发放','签收','归还','验收']} done={step}/>
    {step===4&&<Reveal t={elapsed}><Note x={548} y={437} w={632}>归还验收完成</Note></Reveal>}
    <Action state={s}/>
  </>;
}

function Warehouse({elapsed}:{elapsed:number}) {
  const p=ramp(elapsed,0,31);
  const done=p>.99;
  return <>
    <Box x={28} y={22} className="flexrow"><Tag>同组织库位调拨</Tag><h2>打印纸　·　批次总可用 8 箱</h2></Box>
    {[0,1].map(i=><Paper key={i} lift x={22+i*651} y={120} w={585} h={400}>
      <Box x={33} y={26}><h3>{i?'部门仓':'总仓'}</h3></Box>
      <Box x={416} y={17} style={{fontWeight:700,fontSize:41,color:c.blue}}>{i?(done?2:0):(done?6:8)} 箱</Box>
    </Paper>)}
    {Array.from({length:8},(_,i)=>{
      // 只有最后两箱移动，移入时刻与两侧数量结转一致。
      const move=i>=6?p:0;
      const x=59+(i%4)*127+move*(651-2*127);
      const y=230+Math.floor(i/4)*123-Math.sin(move*Math.PI)*107;
      return <Box key={i} x={x} y={y}><Artwork kind="box" size={112}/></Box>;
    })}
    <Box x={49} y={563} w={1156} className="flexrow" style={{fontWeight:600,color:c.good,opacity:ramp(elapsed,28,10)}}>
      <CheckCircle2 size={30}/>最近库存调拨　　总仓 → 部门仓　　打印纸　2 箱
    </Box>
  </>;
}
export function Procurement(s:State) {
  const {step,elapsed}=s;
  return <>
    {step===4?<Warehouse elapsed={elapsed}/>:<Paper w={1280} h={640} lift>
      <Heading title={step===3?'采购入库':'采购申请'} icon={PackageCheck} sub={['采购经办人 · 询价','采购经办人 · 下单','验收人 · 到货后','管理员 · 操作与流水'][step]}/>
      <Steps names={['审批','询价','下单','验收入库']} x={623} w={600} y={57} done={step+1}/>
      <Box x={71} y={172}><Artwork kind="box" size={360}/></Box>
      <Box x={540} y={166} w={682}>
        <h2 style={{fontSize:40}}>{e.purchase}　8 箱</h2>
        <div className="muted mt-3">{step<2?'采购申请　HX20270426-…0826':e.order}</div>
        {step===3&&<div className="mt-3 flexrow"><Tag>批次流水</Tag><small>已入库 8 箱　预警线 2 箱</small></div>}
      </Box>
      <Reveal t={elapsed}>
        {step===3?<><Field x={540} y={336} w={309} label="调出库位" value="总仓"/><Field x={882} y={336} w={311} label="调入库位" value="部门仓"/>
          <Box x={541} y={491} style={{fontSize:23}}>2 箱　·　部门领用备货</Box></>:
          <Field x={540} y={322} w={654} label={['询价供应商　/　询价单价（元）','下单说明','验收说明'][step]} value={['华东文具　　120.00','确认订购','8 箱到货，数量无误'][step]}/>}
      </Reveal>
    </Paper>}
    <Action state={s}/>
  </>;
}

export function Finance(s:State) {
  const {step,elapsed}=s;
  const p=step===3?ramp(elapsed,4,23):0;
  const amount='¥'+e.amount;
  return <>
    <Heading icon={step<2?ReceiptText:step===2?Calculator:Banknote} title={['智能办理','费用报销 · 请核对申请','费用预算','报销明细台账'][step]}
      sub={['员工 · 办理指令','员工 · 预览有效期 10 分钟','管理员 · 已提交','管理员 · 终审通过后'][step]}/>
    {step===0?<><Field label="办理指令" x={57} y={207} w={1153} active value={typeIn(e.expense,elapsed,29)}/>
      <Box x={57} y={370} className="muted">确认后才会提交。</Box></>:
      step===1?<Reveal t={elapsed}>
        <Box x={55} y={187}><h2>交通　·　客户拜访</h2><div className="kpi mt-4" style={{color:c.blue}}>{amount}</div></Box>
        <Box x={57} y={352} className="muted">流程　直属主管审批</Box>
        <Field label="再次输入金额（元）" value={typeIn(e.amount,elapsed-8,21)} active x={57} y={452} w={648}/>
      </Reveal>:<>
        <Box x={58} y={150} w={1158} className="line" h={77}><b>交通</b>　　 预算 ¥5,000.00　　 可用 ¥4,947.50</Box>
        <Box x={57} y={273} className="muted">累计预占</Box><Box x={689} y={273} className="muted">累计已核准</Box>
        <Box x={58} y={322} className="kpi" style={{opacity:p,color:c.muted}}>¥0.00</Box>
        <Box x={689} y={322} className="kpi" style={{opacity:1-p,color:c.muted}}>¥0.00</Box>
        <Box x={58+p*631} y={322-Math.sin(p*Math.PI)*45} className="kpi" style={{color:p>.85?c.good:c.blue}}>{amount}</Box>
        {step===3?<Reveal t={elapsed-23}><Note y={459}>账目核对一致　　客户拜访 · {amount} · 已通过</Note></Reveal>:
          <Box x={58} y={461}><Tag>已提交 · 审批中</Tag></Box>}
      </>}
    <Action state={s}/>
  </>;
}
