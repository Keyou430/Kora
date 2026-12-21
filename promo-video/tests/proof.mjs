import {existsSync,mkdirSync} from 'node:fs';
import {resolve} from 'node:path';
import {bundle} from '@remotion/bundler';
import {enableTailwind} from '@remotion/tailwind-v4';
import {openBrowser,renderStill,selectComposition} from '@remotion/renderer';

mkdirSync('out',{recursive:true});
mkdirSync('.work',{recursive:true});
process.env.TEMP=process.env.TMP=resolve('.work');
const local='C:/Program Files/Google/Chrome/Application/chrome.exe';
const browserExecutable=process.env.REMOTION_BROWSER_EXECUTABLE ?? (existsSync(local)?local:null);
const serveUrl=await bundle({entryPoint:resolve('tests/boards.tsx'),webpackOverride:enableTailwind,
  outDir:resolve('.work/proof-bundle')});
const browser=await openBrowser('chrome',{browserExecutable});
try {
  const opts={serveUrl,puppeteerInstance:browser,browserExecutable};
  const composition=await selectComposition({...opts,id:'Boards'});
  for(let frame=0;frame<4;frame++){
    const output=resolve('out','board-'+(frame+1)+'.png');
    await renderStill({...opts,composition,frame,output,imageFormat:'png',overwrite:true});
    console.log(output);
  }
} finally {
  await browser.close({silent:true});
}
