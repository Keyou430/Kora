import {useId} from 'react';
import {colors as c} from '../config';
export type ArtKind='plan'|'badge'|'projector'|'chart'|'laptop'|'book'|'box';

// 本地矢量插画。每个实例隔离渐变 ID，转场叠加时不会串色。
export function Artwork({kind,size=265}:{kind:ArtKind;size?:number}) {
  const id=useId().replace(/\W/g,'');
  const fill=(name:string)=>'url(#'+id+name+')';
  const colors=[['#fcfeff','#b6d1ff'],['#76b9ff','#2050ed'],['#3772ed','#102e97'],['#4de6ce','#079a99'],['#ffffff','#e3eeff']];
  return <svg width={size} height={size*.84} viewBox="0 0 320 270" overflow="visible" style={{filter:'drop-shadow(0px 15px 12px #2458da20)'}}>
    <defs>{colors.map(([a,b],i)=><linearGradient id={id+i} key={i} x1=".2" x2=".8" y1="0" y2="1">
      <stop stopColor={a}/><stop offset="1" stopColor={b}/>
    </linearGradient>)}</defs>
    {kind==='plan'&&<g transform="translate(3 -3)">
      <path d="M10 163 163 80 308 157 308 170 156 258 10 176Z" fill={fill('2')}/>
      <path d="M10 162 164 74 308 157 156 244Z" fill={fill('1')}/>
      <path d="M10 130 164 42 308 125 156 212 10 140Z" fill={fill('0')} stroke="#fff" strokeWidth="3"/>
      <g transform="matrix(.93 .52 -.95 .54 169 12)">
        <rect x="0" y="0" width="141" height="150" rx="5" fill={fill('1')} stroke="white" strokeWidth="3"/>
        {Array.from({length:9},(_,i)=><path key={i} d={'M0 '+(15+i*15)+'H141 M'+(i*15+10)+' 0V150'} stroke="white" opacity=".25"/>)}
        <path d="M23 114V23H117V127H23M23 70H56M77 70H117M67 23V51M68 93V127" stroke="white" strokeWidth="4" fill="none"/>
      </g>
      <path d="M241 98v-70l23-13 23 12v69l-22 13Z" fill={fill('2')}/>
      <path d="M241 28 264 15 287 27 265 41Z" fill={fill('0')}/><path d="M265 41 287 27V96L265 109Z" fill={fill('1')}/>
    </g>}
    {kind==='badge'&&<g transform="rotate(9 160 140)">
      <rect x="57" y="47" width="212" height="190" rx="23" fill={fill('2')} transform="rotate(-19 163 145)"/>
      <rect x="46" y="45" width="228" height="192" rx="23" fill={fill('4')} stroke="white" strokeWidth="4"/>
      <path d="M46 98V67Q46 45 68 45H252Q274 45 274 67V98Z" fill={fill('1')}/>
      <rect x="129" y="62" width="62" height="13" rx="6" fill="#1337a2"/>
      <rect x="149" y="4" width="22" height="65" rx="7" fill={fill('0')} stroke="white" strokeWidth="2"/>
      <circle cx="113" cy="146" r="24" fill={fill('1')}/><path d="M71 207Q72 172 113 172Q154 172 155 207Z" fill={fill('1')}/>
      <path d="M175 138H241M175 161H231M175 184H215" stroke="#9ebbf0" strokeWidth="9" strokeLinecap="round"/>
      <circle cx="253" cy="209" r="40" fill={fill('3')} stroke="white" strokeWidth="5"/><path d="m235 209 12 12 23-26" stroke="white" fill="none" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round"/>
    </g>}
    {kind==='projector'&&<>
      <path d="M30 112 125 57 296 94V172Q296 182 284 189L207 231Q202 234 188 231L39 196Q25 192 25 179V120Z" fill={fill('0')}/>
      <path d="M199 156 296 101V173Q296 184 283 190L199 232Z" fill="#7ca5ed"/>
      <path d="M25 117Q25 110 40 102L115 61Q124 56 139 59L282 90Q308 96 285 109L211 153Q201 159 187 156L44 126Q25 123 25 117Z" fill={fill('4')} stroke="white" strokeWidth="3"/>
      {Array.from({length:6},(_,i)=><path key={i} d={'M'+(52+i*9)+' '+(149+i*2)+'v24'} stroke="#7599d8" strokeWidth="4" strokeLinecap="round"/>)}
      <path d="M125 81 197 97M111 90 183 106" stroke="#b9d4ff" strokeWidth="6" strokeLinecap="round"/>
      <ellipse cx="157" cy="184" rx="38" ry="42" fill="#335ab8" transform="rotate(-12 157 184)"/>
      <ellipse cx="146" cy="190" rx="34" ry="39" fill="#102562" stroke="#6599ff" strokeWidth="5"/>
      <ellipse cx="148" cy="188" rx="24" ry="27" fill={fill('1')}/><ellipse cx="156" cy="180" rx="10" ry="12" fill="#bde6ff"/>
      <path d="M239 156 266 141M239 170 266 155M239 184 266 169" stroke="#446cb5" strokeWidth="6" strokeLinecap="round"/>
    </>}
    {kind==='chart'&&<>
      <path d="M18 183 153 110 303 180V195L172 262 18 198Z" fill={fill('0')}/><path d="M18 183 153 110 303 180 172 247Z" fill={fill('4')}/>
      {[74,117,164].map((h,i)=><g key={i} transform={'translate('+(63+i*73)+' '+(187+i*9)+')'}>
        <path d={'M0 0v-'+h+'l24 13v'+h+'Z'} fill={fill(i===0?'0':'1')}/>
        <path d={'M24 13v-'+h+'l25 -13v'+h+'Z'} fill={fill(i===0?'1':'2')}/>
        <path d={'M0 -'+h+'l24 -13 25 13-25 13Z'} fill={fill('0')}/>
      </g>)}
    </>}
    {kind==='laptop'&&<>
      <path d="M51 38Q52 20 69 24L280 64Q290 66 290 79L278 205 41 160Z" fill="#1b3372"/>
      <path d="M61 36 279 76 268 190 50 151Z" fill={fill('1')}/>
      <path d="M52 139 276 86 270 137 145 170Z" fill="#bbdcff" opacity=".48"/>
      <path d="M41 160 278 205 234 248Q229 253 216 251L4 204V194Z" fill="#89aae6"/>
      <path d="M41 158 278 203 224 242 4 194Z" fill={fill('4')}/>
      {[0,1,2].map(i=><path key={i} d={'M'+(56-i*9)+' '+(172+i*7)+'l190 38'} stroke="#6991d5" strokeWidth="5" strokeDasharray="11 3"/>)}
      <path d="M95 207 142 216 132 223 84 213Z" fill="#b7cef5"/>
    </>}
    {kind==='book'&&<g transform="rotate(-12 160 135)">
      <path d="M69 24H240L268 52V245H69Q50 245 50 224V45Q50 24 69 24Z" fill={fill('2')}/>
      <rect x="61" y="52" width="203" height="184" rx="15" fill="white"/>
      <path d="M67 12H248Q258 12 258 24V214H67Q50 214 50 230V31Q50 12 67 12Z" fill={fill('1')}/>
      <path d="M75 12V214" stroke="#648bfc" strokeWidth="3"/>
      <path d="M110 71H210M110 95H174" stroke="white" strokeWidth="10" strokeLinecap="round"/>
      <path d="M185 12V141L204 128 223 141V12Z" fill={fill('0')}/>
    </g>}
    {kind==='box'&&<>
      <path d="M27 79 159 13 293 79 293 191 159 260 27 191Z" fill={fill('1')}/>
      <path d="M27 79 159 13 293 79 159 148Z" fill={fill('0')}/><path d="M159 148 293 79V191L159 260Z" fill={fill('2')}/>
      <path d="M80 52 109 38 241 106V157L211 171V120Z" fill="white" opacity=".74"/>
      <path d="M52 143 114 175V206L52 173Z" fill="white" opacity=".89"/>
    </>}
  </svg>;
}
