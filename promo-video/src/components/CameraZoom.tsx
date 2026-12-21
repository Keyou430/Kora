import type {PropsWithChildren} from 'react';
import {colors, motion} from '../config';
import {cursorAt, ramp, type State} from '../motion';

export function CameraZoom({children, state}: PropsWithChildren<{state: State}>) {
  const {shot, f} = state;
  const {x,y} = cursorAt(shot, f);
  // 推近与压暗共用一个包络，跨点击时不叠加，避免镜头反复抽动。
  const focus = Math.max(0, ...shot.cues.map(({f:at}) =>
    ramp(f, at-23, 20) * (1 - ramp(f, at+10, 22))));
  const scale = 1 + (shot.layout === 'desk' ? .074 : motion.zoom - 1) * focus;
  const dx = (640 - x) * (scale-1) * .56;
  const dy = (320 - y) * (scale-1) * .55;
  return <div style={{position:'absolute', inset:0, transform:'translate('+dx+'px,'+dy+'px) scale('+scale+')'}}>
    {children}
    <div className="absolute inset-0 pointer-events-none" style={{opacity: focus, borderRadius:22, zIndex:16,
      background:'radial-gradient(ellipse 560px 420px at '+x+'px '+y+'px, transparent 18%, '+colors.navy+'15 100%)'}}/>
  </div>;
}
