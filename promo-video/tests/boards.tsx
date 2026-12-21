import {Composition, Freeze, registerRoot, useCurrentFrame} from 'remotion';
import {MainVideo} from '../src/MainVideo';
import {timeline, durationInFrames} from '../src/config';
import '../src/styles.css';

// 每页六帧，经由成片本身取样，覆盖正式转场时间轴及坐标变换。
const samples = [
  106,207,42,90,212,184,73,157,142,257,49,148,
  109,208,194,248,223,138,198,189,132,65,186,138,
];
function Board() {
  const page=useCurrentFrame()%4;
  return <div style={{background:'#bac9df',width:1612,height:1366,position:'relative'}}>
    {timeline.slice(page*6,page*6+6).map((shot,i)=>
      <div key={shot.id} style={{position:'absolute',width:800,height:450,overflow:'hidden',left:4+i%2*804,top:4+Math.floor(i/2)*454}}>
        <div style={{width:1920,height:1080,position:'absolute',transformOrigin:'0 0',transform:'scale(0.4166666666666667)'}}>
          <Freeze frame={shot.start+samples[shot.id-1]}><MainVideo/></Freeze>
        </div>
      </div>)}
  </div>;
}
function Root() {
  // Freeze 会将取样帧限制在合成长度内，审阅图须保留完整的 5760 帧。
  return <Composition id="Boards" component={Board} width={1612} height={1366} fps={30} durationInFrames={durationInFrames}/>;
}
registerRoot(Root);
