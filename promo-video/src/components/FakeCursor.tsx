import {interpolate} from 'remotion';
import {colors as c, motion} from '../config';
import {clamp, cursorAt, ramp, type State} from '../motion';

export function FakeCursor({shot, f}: State) {
  const {x, y} = cursorAt(shot, f);
  const click = shot.cues.find(a => !a.hoverOnly && f >= a.f - 3 && f < a.f + motion.ripple);
  const dt = click ? f - click.f : -3;
  const scale = interpolate(dt, [-3, 0, 6], [1, .85, 1], clamp);
  const wave = ramp(dt, 0, motion.ripple);
  const opacity = ramp(f, 6, 10) * (1 - ramp(f, shot.frames - 25, 14));
  return <div className="absolute inset-0 pointer-events-none" style={{zIndex: 30, opacity}}>
    {click && dt >= 0 && <div style={{position:'absolute', left:click.x - 48, top:click.y - 48,
      width:96, height:96, borderRadius:'50%', border:'3px solid '+c.sky, background:c.blue+'28',
      opacity:1 - wave, transform:'scale(' + (.16 + wave) + ')'}}/>}
    <svg width="40" height="49" viewBox="0 0 40 49" style={{position:'absolute', left:x-4, top:y-4,
      filter:'drop-shadow(0 3px 4px #05153955)', transformOrigin:'4px 4px', transform:'scale('+scale+')'}}>
      <path d="M4 4 34 27 21 28 28 42 21 45 14 31 4 40Z" fill="#111827" stroke="white" strokeWidth="3.6" strokeLinejoin="round"/>
    </svg>
  </div>;
}
