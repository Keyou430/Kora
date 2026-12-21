import {Composition, registerRoot} from 'remotion';
import {durationInFrames,video} from './config';
import {MainVideo} from './MainVideo';
import './styles.css';

function Root() {
  return <Composition id="MainVideo" component={MainVideo} width={video.width} height={video.height}
    fps={video.fps} durationInFrames={durationInFrames}/>;
}
registerRoot(Root);
