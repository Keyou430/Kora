import {ChartColumn, CheckCheck, ClipboardList, Download, FileDown, FileText, ListFilter, Search, ShieldCheck} from 'lucide-react';
import {colors as c,examples as e} from '../config';
import {ramp,typeIn,type State} from '../motion';
import {Action,Box,Field,Heading,Paper,Reveal,Row,Tag} from '../components/Ui';

const groups = [
  {title:'业务办结数 / 提交数',rows:[['采购申请',14,18],['入职登记',10,12],['报修工单',8,11],['费用报销',4,7]]},
  {title:'部门在办数 / 提交数',rows:[['项目部',6,24],['行政部',3,11],['财务部',2,8],['人事部',1,5]]},
] as const;

export function Insights(s:State) {
  const {step,f,elapsed}=s;
  return <>
    {step===0?<><Heading icon={ChartColumn} title="运营分析 · 本组织"/>
      {['办理中','节点超时','已办结','平均办结时长'].map((name,i)=>
        <Box key={name} x={47+i*301} y={126} w={283} h={127} style={{background:i===1?c.warm:c.mist,borderRadius:15,padding:'16px 24px'}}>
          <small>{name}</small>
          <div className="kpi mt-1" style={{fontSize:43,color:i===1?c.amber:c.ink}}>
            {i===3?(12.6*ramp(f,8,30)).toFixed(1)+' h':Math.round([12,2,36][i]*ramp(f,8,30))}
          </div>
        </Box>)}
      {groups.map(({title,rows},j)=>
        <Box x={51+j*604} y={286} w={553} key={title}>
          <h3>{title}</h3>
          {rows.map(([v,n,total],i)=><div className="flexrow mt-4" key={v} style={{fontSize:21}}>
            <span style={{width:100}}>{v}</span>
            <div style={{width:311,height:15,borderRadius:10,background:'#e9eff9'}}>
              <div style={{width:100*n/total*ramp(f,16+i*3,29)+'%',height:15,borderRadius:10,background:j?c.aqua:c.blue}}/>
            </div><b style={{width:89,textAlign:'right'}}>{n} / {total}</b>
          </div>)}
        </Box>)}
      <Box x={49} y={551} w={1170} h={61} className="flexrow" style={{borderTop:'1px solid '+c.line,paddingTop:16}}>
        <b>预算执行</b><span className="tiny">总额 ¥5,000.00　　预占 ¥0.00　　已用 ¥52.50</span>
      </Box>
    </>:<Reveal t={elapsed}>
      <Heading icon={ClipboardList} title="全部单据" sub="当前可见 · 48 条"/>
      {['采购申请','报修工单','费用报销','入职登记'].map((v,i)=>
        <Row key={v} y={144+i*111} icon={FileText} title={v} detail={'HX20270426-…0'+(826-i)} end={<Tag tone={i===1?'blue':'good'}>{i===1?'办理中':'已办结'}</Tag>}/>)}
    </Reveal>}
    <Action state={s} subtle/>
  </>;
}
export function Exports(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading icon={step===3?ShieldCheck:step===0?ListFilter:FileDown} title={['全部单据','自定义报表','自定义报表','申请明细导出'][step]}
      sub="业务台账 · 采购申请"/>
    {step===0?<><Field x={61} y={148} label="业务类型" w={498} value="采购申请" icon={Search}/>
      <Field x={629} y={148} label="办理进度" w={562} value="全部进度"/>
      <Row x={43} y={308} w={1158} title="采购申请　·　18 单" icon={ClipboardList} end={<Tag>已筛选</Tag>}/></>:
      step===3?<Reveal t={elapsed}>
        <Box x={59} y={176} w={1160} className="flexrow" style={{fontSize:27,color:c.amber}}><ShieldCheck size={31}/>含事由的明细需审批，批准后 24 小时内可下载一次。</Box>
        <Field x={58} y={283} label="导出用途" w={1148} value={typeIn(e.exportReason,elapsed,21)} active/>
        <Box x={61} y={452} className="tiny">沿用列表筛选，报表日期不带入。</Box>
        <Box x={61} y={498} className="tiny">仅含本人或当前办理的已提交单据，限 1 至 500 条。</Box>
      </Reveal>:<>
        <Box x={56} y={146} w={1157} h={75} className="flex items-center justify-between" style={{padding:'0 20px',background:c.mist,borderRadius:13}}>
          <b>按办理进度分组</b><span>2027-04-01　至　2027-04-30</span>
        </Box>
        {['已办结','办理中','审批中'].map((v,i)=><Box key={v} x={67} y={248+i*61} className="flexrow">
          <span style={{width:109}}>{v}</span><div style={{width:798}}><div style={{height:20,width:[775,168,56][i]*ramp(s.f,51,25),background:i===0?c.blue:c.sky,borderRadius:6}}/></div>
          <b>{[14,3,1][i]} 单</b></Box>)}
        {step===2&&<Box x={830} y={497} className="flexrow" style={{color:c.good}}><CheckCheck size={30}/>业务统计.csv</Box>}
        {step===1&&<Box x={60} y={491} className="flexrow"><Download size={25} color={c.muted}/><small>按当前筛选条件汇总</small></Box>}
      </>}
    <Action state={s} subtle={step===2}/>
  </>;
}
