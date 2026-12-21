import {ArrowUpRight, CheckCircle2} from 'lucide-react';
import {brand, colors as c, opening} from '../config';
import {ramp,settle,type State} from '../motion';
import {Brand, Mark, Backdrop} from '../components/Brand';
import {Artwork, type ArtKind} from '../components/Artwork';
import {Box, Paper} from '../components/Ui';

const art: ArtKind[]=['plan','badge','projector','chart'];
export function Bookends({shot,f}: State) {
  const end=shot.id===24;
  const leave=end ? ramp(f,36,34):0;
  const start=end ? 0 : settle(f,35);
  const t=f-52;
  return <>
    <Backdrop f={end?Math.min(f,90):f}/>
    <div className="absolute inset-0" style={{opacity:1-leave,transform:'scale('+(1-leave*.25-(end?0:ramp(f,145,35)*.052))+')'}}>
      <Box x={139} y={79}><Brand size={38}/></Box>
      <Box x={964} y={91} w={820} style={{textAlign:'right',fontSize:25,color:c.muted}}>{brand.product}</Box>
      <Box y={158} w={1920} style={{textAlign:'center',fontSize:84,letterSpacing:-4,fontWeight:700,transform:'translateY('+(1-start)*(end?0:9)+'px)'}}>
        {end ? '一起，把事办成。' : brand.title}
      </Box>
      <Box x={140} y={1000} style={{fontSize:20,color:c.muted}}>{brand.sample}</Box>
      {opening.map(([dept,question,subject,before,after],i)=>{
        const p=end?1:settle(f-[0,6,10,13][i],30);
        const hi=end?1:ramp(f,14+i*33,10)*(1-ramp(f,48+i*33,15));
        return <Paper key={dept} x={140+i%2*835} y={327+Math.floor(i/2)*323} w={804} h={293}
          style={{transform:'translateY('+((1-p)*48-hi*6)+'px) scale('+(1+hi*.012)+')',
            opacity:.68+p*.32,background:'linear-gradient(115deg,white 48%,#e7efff)',overflow:'hidden',
            border:'2px solid '+(hi>.5?'#b1ccff':'white'),boxShadow:'0 23px 58px -25px rgba(32,76,164,'+(.24+hi*.16)+')'}}>
          <Box x={42} y={33} className="flexrow" style={{color:c.blue,fontSize:24,fontWeight:650}}>{dept}<ArrowUpRight size={25}/></Box>
          <Box x={42} y={95} style={{fontWeight:700,fontSize:44,letterSpacing:-1.5}}>{end?subject:question}</Box>
          <Box x={42} y={205} className="flexrow" style={{fontSize:23,color:end?c.good:c.muted}}>
            {end?<CheckCircle2 size={27}/>:<span style={{width:10,height:10,background:c.blue,borderRadius:10}}/>}
            {end?after:subject+'　'+before}
          </Box>
          <Box x={513} y={26} style={{transform:'translateY('+(-10*hi)+'px) rotate('+(1-hi)*3+'deg)'}}><Artwork kind={art[i]} size={259}/></Box>
        </Paper>;
      })}
    </div>
    {end && t>=0 && <Box y={320} w={1920} className="flex flex-col items-center">
      <div className="flex items-center gap-7" style={{fontWeight:700,fontSize:94,letterSpacing:-3,opacity:ramp(t,0,16)}}>
        <Mark t={t} size={132}/>{brand.word}<span style={{height:82,width:3,background:'#b5c7e6'}}/>
        <span style={{fontSize:70}}>{brand.product}</span>
      </div>
      <div style={{marginTop:75,color:c.blue,fontSize:48,fontWeight:600,letterSpacing:-1,opacity:ramp(t,15,20),transform:'translateY('+(1-settle(t-13,23))*16+'px)'}}>{brand.cta}</div>
    </Box>}
  </>;
}
