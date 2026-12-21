import type {CSSProperties, ComponentType} from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {slide} from '@remotion/transitions/slide';
import {Easing} from 'remotion';
import {brand, colors, timeline, video, type Scene} from './config';
import {sceneState,type State} from './motion';
import {Stage} from './components/Stage';
import {Bookends} from './scenes/Bookends';
import {Applications, Handover, Inbox, Portal, Reminders, Supervision} from './scenes/Office';
import {Assistant, Knowledge, Reports} from './scenes/Intelligence';
import {Personnel, Recruitment, Training} from './scenes/People';
import {Assets, Finance, Procurement, Repairs} from './scenes/Operations';
import {Monitor, Organization, Systems, Workflow} from './scenes/Management';
import {Exports, Insights} from './scenes/Analytics';

const scenes: ComponentType<State>[] = [
  Bookends, Portal, Applications, Inbox, Reminders, Handover, Supervision,
  Knowledge, Assistant, Reports, Recruitment, Personnel, Training, Repairs,
  Assets, Procurement, Finance, Organization, Workflow, Monitor, Systems,
  Insights, Exports, Bookends,
];
const theme = {'--font':brand.font,...Object.fromEntries(Object.entries(colors)
  .filter(([,v])=>typeof v==='string').map(([key,value])=>['--'+key,value]))} as CSSProperties;

export function SceneFrame({shot,frame}:{shot:Scene;frame:number}) {
  const state=sceneState(shot,frame);
  const Content=scenes[shot.id-1];
  return <AbsoluteFill className="movie" style={{...theme,overflow:'hidden',background:colors.mist}}>
    {shot.layout==='cover'?<Bookends {...state}/>:<Stage state={state}><Content {...state}/></Stage>}
  </AbsoluteFill>;
}
function LocalScene({shot}:{shot:Scene}) {
  const frame=useCurrentFrame();
  return <SceneFrame shot={shot} frame={frame}/>;
}
const timing=linearTiming({durationInFrames:video.overlap,easing:Easing.bezier(.4,0,.2,1)});
export function MainVideo() {
  return <TransitionSeries>{timeline.flatMap((shot,i)=>{
    // 章节交界横移，同章以短叠化衔接。返回直接子节点，保持序列帧数可推导。
    const cut=i>1 && shot.group!==timeline[i-1].group && shot.layout!=='cover';
    const seq=<TransitionSeries.Sequence key={shot.id} name={shot.name} durationInFrames={shot.duration}>
      <LocalScene shot={shot}/>
    </TransitionSeries.Sequence>;
    if(!i) return [seq];
    const transition=cut ?
      <TransitionSeries.Transition key={'cut'+i} presentation={slide({direction:'from-right'})} timing={timing}/> :
      <TransitionSeries.Transition key={'fade'+i} presentation={fade()} timing={timing}/>;
    return [transition,seq];
  })}</TransitionSeries>;
}
