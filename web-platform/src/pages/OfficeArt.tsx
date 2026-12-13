export function Brand() {
  return (
    <div className="hx-brand">
      <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden>
        <path fill="#214df7" d="M3 10 15 3v12L3 22zm22 15 12-7v12L25 37z" />
        <path fill="#326aff" d="M3 26 37 6v9L3 35z" />
        <path fill="#639cff" d="M3 26 15 19v9L3 35zm22-13L37 6v9l-12 7z" />
      </svg>
      衡序
    </div>
  );
}
// 等距楼体共享窗格和玻璃材质，保持不同视口下的轮廓清晰。
function Tower({
  x,
  y,
  w,
  h,
  opacity = 1,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  opacity?: number;
}) {
  const d = w * 0.23;
  return (
    <g transform={"translate(" + x + " " + y + ")"} opacity={opacity}>
      <path
        d={"M0 0 " + w / 2 + " " + -d + " " + w + " 0 " + w / 2 + " " + d + "Z"}
        fill="#f9feff"
      />
      <g transform="skewY(24.7)">
        <rect width={w / 2} height={h} fill="url(#sunlit)" />
        <rect width={w / 2} height={h} fill="url(#grid)" />
      </g>
      <g transform={"translate(" + w + " 0) skewY(-24.7)"}>
        <rect x={-w / 2} width={w / 2} height={h} fill="url(#glass)" />
        <rect x={-w / 2} width={w / 2} height={h} fill="url(#grid)" />
      </g>
    </g>
  );
}
export function Skyline() {
  return (
    <svg className="hx-sky" aria-hidden viewBox="0 0 760 210" preserveAspectRatio="xMaxYMax meet">
      <defs>
        <linearGradient id="glass" x2="1" y2="1">
          <stop stopColor="#62a1fa" />
          <stop offset="1" stopColor="#bde3ff" />
        </linearGradient>
        <linearGradient id="sunlit" x2=".2" y2="1">
          <stop stopColor="#fcfeff" />
          <stop offset="1" stopColor="#acd7ff" />
        </linearGradient>
        <linearGradient id="jet" x2=".6" y2="1">
          <stop stopColor="#73c5ff" />
          <stop offset="1" stopColor="#1963f9" />
        </linearGradient>
        <pattern id="grid" width="6" height="7" patternUnits="userSpaceOnUse">
          <path d="M0 7V0H6" fill="none" stroke="white" opacity=".72" strokeWidth="1.2" />
        </pattern>
      </defs>
      <circle cx="539" cy="161" r="146" fill="#fff" opacity=".25" />
      <g fill="white" opacity=".8">
        <path d="M90 80q6-7 18-6 12-23 34-8 12-6 25 7 9-1 16 7Z" />
        <path d="M533 63q11-8 20-6 17-20 35-5 11-4 21 5 16-1 25 6Z" />
        <path d="M344 119q7-7 19-5 15-17 34 0 12-1 25 5Z" />
      </g>
      <path fill="#c7e2fc" d="M68 210Q255 138 321 167T520 131L760 102V210" />
      {Array.from({ length: 28 }, (_, i) => (
        <rect
          key={i}
          x={200 + i * 21}
          y={188 - ((i * 13) % 58)}
          width={11 + (i % 10)}
          height="95"
          fill="#a5cefd"
          opacity=".38"
        />
      ))}
      <Tower x={345} y={168} w={56} h={70} opacity={0.55} />
      <Tower x={423} y={136} w={63} h={108} opacity={0.68} />
      <Tower x={490} y={108} w={72} h={130} />
      <Tower x={546} y={67} w={64} h={185} />
      <Tower x={564} y={91} w={68} h={160} />
      <Tower x={641} y={98} w={88} h={160} opacity={0.74} />
      <Tower x={725} y={78} w={65} h={170} opacity={0.52} />
      <Tower x={470} y={163} w={110} h={70} />
      <Tower x={605} y={151} w={107} h={95} />
      <path d="M0 210C285 202 259 152 431 185S637 161 760 164V210" fill="#aed4ff" opacity=".69" />
      <path d="M0 210Q255 138 478 198T760 188V210" fill="#f5fbff" opacity=".58" />
      <path
        d="M19 163C155 223 290 88 235 103S238 192 361 88"
        fill="none"
        stroke="#6ba4fb"
        strokeDasharray="6 6"
        strokeWidth="1.8"
      />
      <g transform="translate(300 19) rotate(-7 78 48)">
        <path d="M2 37 158 8 52 60Z" fill="url(#jet)" />
        <path d="M52 60 158 8 64 95Z" fill="#2855db" />
        <path d="M64 95 69 64 158 8Z" fill="#8dcaff" />
        <path d="M69 64 158 8 116 106Z" fill="url(#jet)" />
        <path d="M2 37 158 8 52 60 69 64 158 8" fill="none" stroke="white" opacity=".6" />
      </g>
    </svg>
  );
}
