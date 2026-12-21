import {Easing, interpolate, spring} from 'remotion';
import {motion, video, type Scene} from './config';
export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
export const ramp = (t: number, start: number, length: number) =>
  interpolate(t, [start, start + length], [0, 1], {...clamp, easing: Easing.bezier(.32, 0, .17, 1)});
export const settle = (t: number, duration = 24) => spring({
  frame: Math.max(0, t), fps: video.fps, durationInFrames: duration,
  config: {damping: 22, stiffness: 152, mass: .84, overshootClamping: true},
});
export const typeIn = (text: string, t: number, length = 28) =>
  text.slice(0, Math.floor(interpolate(t, [0, length], [0, text.length], clamp)));
// 点击在下压后才更换内容，纯悬停保留原画面。每一帧可直接寻址，无定时器或可变状态。
export function sceneState(shot: Scene, frame: number) {
  const f = Math.min(frame, shot.frames - 1);
  const step = shot.cues.filter(c => !c.hoverOnly && f >= c.f + motion.response).length;
  const elapsed = f - (step ? shot.cues[step - 1].f + motion.response : 0);
  return {shot, f, step, elapsed, view: shot.views[step] ?? shot.name};
}
export type State = ReturnType<typeof sceneState>;
export function cursorAt(shot: Scene, f: number) {
  let x = motion.cursorStart.x as number, y = motion.cursorStart.y as number;
  for (const [i, cue] of shot.cues.entries()) {
    const t = f - (cue.f - motion.hover - motion.move);
    if (t < 0) break;
    const p = settle(t, motion.move);
    const bend = Math.sin(Math.PI * p) * Math.min(52, Math.hypot(cue.x - x, cue.y - y) * .12);
    x += (cue.x - x) * p;
    y += (cue.y - y) * p + (i % 2 ? bend : -bend);
  }
  const last = shot.cues.at(-1);
  const release = last && !last.hoverOnly ? settle(f - last.f - 16, motion.release) : 0;
  return {x: x + (motion.cursorEnd.x - x) * release, y: y + (motion.cursorEnd.y - y) * release};
}
