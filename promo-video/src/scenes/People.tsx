import {BookOpen, CalendarDays, ClipboardCheck, FileUser, GraduationCap, Heart, MapPin, Search, UsersRound} from 'lucide-react';
import {colors as c,examples as e} from '../config';
import {typeIn,type State} from '../motion';
import {Action,Avatar,Box,Field,Heading,Note,Paper,Reveal,Row,Steps,Tag} from '../components/Ui';
import {Artwork} from '../components/Artwork';
import {Phone} from './Office';

export function Recruitment(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading title={['招聘管理','应聘申请','面试评价','录用审批','应聘申请 · 已通过'][step]} icon={UsersRound}
      sub={['招聘需求已通过 · 内部成员应聘','安排或调整面试','面试后 · 面试人周航','录用审批人陈昕','录用审批已完成 · 陈昕'][step]}/>
    <Reveal t={elapsed}>
      {step===0?<><Field x={51} y={142} w={768} icon={Search} value={e.candidate}/>
        <Box x={860} y={157}><Tag>搜索档案</Tag></Box>
        <Box x={54} y={266}><h3>人才库</h3></Box>
        {['林悦','宋佳'].map((v,i)=><Row y={325+i*103} key={v} title={v+'　·　'+e.candidate} detail={'应聘申请　#'+(1028+i)} icon={FileUser}
          end={<span style={{color:c.blue,fontSize:22,width:365}}>HX20270422-…{1028+i} · {i?'已通过':'审批中'}</span>}/>)}</>:
        <>
          <Box x={56} y={157} className="flexrow"><Avatar name={e.person} size={70}/><h2>{e.person}　/　{e.candidate}</h2><Tag>{e.jobNo}</Tag></Box>
          {step===1?<><Field x={61} y={287} w={543} label="面试时间（本地）" value="04 月 23 日　14:00" icon={CalendarDays}/>
            <Field x={659} y={287} w={548} label="面试地点" value="华东会议室" icon={MapPin}/></>:<>
            <Steps names={['面试评价','录用审批']} done={step-2} x={66} y={281} w={706}/>
            <Field x={62} y={388} w={713} label="面试评价" active={step===2} value={typeIn('沟通清晰，具备项目协调经验。',step===2?elapsed:49)}/>
            {step===4 && <Note y={521}>面试评价已完成，录用审批已通过</Note>}
          </>}
        </>}
    </Reveal><Action state={s} ghost={step===0} width={step===0?350:undefined}/>
  </>;
}

export function Personnel(s:State) {
  const {step,elapsed}=s;
  return <>
    <Heading icon={FileUser} title={['应聘申请 · 已通过','入职登记','人事登记','人事变动'][step]}
      sub={step===3?'办理进度 · 已归档':step===2?'审批通过后 · 人事管理员登记':'本人录用记录 '+e.jobNo}/>
    <Reveal t={elapsed}>
      <Box x={62} y={159}><Artwork kind="badge" size={step===3?300:370}/></Box>
      {step!==3?<Box x={513} y={158} w={702}>
        <h2 style={{fontSize:40}}>{e.person}　·　{e.candidate}</h2>
        <div className="mt-5 muted">华东分公司　/　项目部</div>
        <div className="mt-9"><Tag tone="good">{step===0?'录用审批通过':'关联录用记录 '+e.jobNo}</Tag></div>
        {step>0&&<div className="mt-6">目标部门与岗位　项目部 · 项目助理</div>}
      </Box>:<>
        <Box x={62} y={457} className="flexrow"><Tag tone="good">入职已登记</Tag><Tag>人事证明</Tag></Box>
        <Phone people/>
      </>}
    </Reveal>
    <Action state={s}/>
  </>;
}
export function Training(s:State) {
  const {step,elapsed}=s;
  return <>
    <Paper w={1280} h={640} lift style={{overflow:'hidden'}}>
      <Box w={474} h={640} style={{background:step<4?'linear-gradient(145deg,#deecff,#afceff)':'linear-gradient(140deg,#fcefe6,#ffdacb)'}}>
        <Box x={69} y={115}>{step<4?<Artwork kind="book" size={338}/>:<Heart size={297} color="#ed7559" strokeWidth={1} fill="#ffab92"/>}</Box>
        <Box x={53} y={467}><h2 style={{fontSize:38}}>{step<4?e.training:e.care}</h2><div className="mt-4 muted">{step<4?'课程库与开班计划':'员工关怀 · 活动反馈'}</div></Box>
      </Box>
      <Box x={474} w={804} h={640}>
        <Heading title={s.view} icon={step<4?GraduationCap:Heart}/>
        <Reveal t={elapsed}>
          {step===0?<><Box x={53} y={166}><h2>{e.training}</h2><div className="mt-5 muted">04 月 27 日　·　讲师　周航</div></Box>
            <Box x={52} y={328}><small>剩余名额</small><div className="kpi mt-2" style={{color:c.blue}}>6 / 24</div></Box></>:
           step===1?<><Box x={52} y={151}><h2>{e.training}</h2><div className="mt-3 muted">开班日期　04 月 27 日</div></Box>
             <Field x={52} y={297} w={676} label="申请事由" active value={typeIn('学习项目交接方法',elapsed,18)}/></>:
           step===2?<><Box x={52} y={164}><h2>报名审批通过后</h2><div className="mt-4 muted">开班当日　04 月 27 日　·　本人签到</div></Box>
             <Row x={38} y={291} w={710} title={e.person} detail={e.training} icon={BookOpen}/></>:
           step===3?<><Box x={48} y={158}><Tag tone="good">已签到</Tag>　培训结束 · 考核人已录入</Box>
             <Box x={50} y={263}><div className="muted">考核成绩</div><div className="kpi mt-3">92 分</div></Box>
             <Box x={48} y={453} className="flexrow"><ClipboardCheck color={c.good}/>评价　通过</Box></>:
           <><Box x={54} y={157}><h2>{e.care}</h2><div className="mt-4 muted">另一份活动申请 · 审批通过且活动结束后</div></Box>
             <Field x={54} y={264} label="活动反馈" w={677} active={step===4} value={typeIn('路线安排合理，期待下次参加。',step===4?elapsed:60,22)}/>
             {step===5&&<Note x={55} y={433} w={681}>活动反馈已提交</Note>}</>}
        </Reveal>
      </Box>
    </Paper><Action state={s}/>
  </>;
}
