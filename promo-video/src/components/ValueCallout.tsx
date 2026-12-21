import {Check} from 'lucide-react';
import {colors as c} from '../config';
import {ramp, settle, type State} from '../motion';

export function ValueCallout({shot, f}: State) {
  const side = shot.layout === 'side';
  const dark = shot.layout === 'ink';
  const last = shot.cues.at(-1)!;
  const t = f - Math.min(shot.frames - 57, last.f + (last.hoverOnly ? -16 : 8));
  if (t < 0) return null;
  const p = settle(t, 19);
  return <div className="flex items-center gap-4 absolute" style={{
    zIndex:40, opacity:p*(1-ramp(f,shot.frames-7,12)), transform:'translateY('+(1-p)*22+'px)',
    ...(side ? {left:112, top:702} : {right:135, bottom:57}),
    color: dark ? c.ink : 'white', background: dark ? c.paper : c.blue,
    padding:'16px 27px', fontSize:29, fontWeight:650, borderRadius:17,
    boxShadow:'0 13px 38px #092e8c30, inset 0 1px 0 #ffffff42'}}>
    <span className="grid place-items-center rounded-full" style={{width:32,height:32,background:dark?c.blue:'white'}}>
      <Check size={22} strokeWidth={3.4} color={dark?'white':c.blue}/>
    </span>{shot.callout}
  </div>;
}
