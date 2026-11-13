// Run with NODE_PATH pointing to an existing Playwright installation.
const {chromium}=require('playwright');
const fs=require('fs');
const out=process.env.IM_BROWSER_RESULTS||'benchmark-results/runtime-search-20261113/browser-results.json';
const questions=process.env.IM_BROWSER_QUESTIONS?JSON.parse(process.env.IM_BROWSER_QUESTIONS):['Hey Echo.','I finally got the little robot head moving.','Search for the opening year of the Sydney Harbour Bridge.','Search for the official height of the Space Needle in feet.','I spilled coffee all over my notes.'];
(async()=>{
 const browser=await chromium.launch({headless:true,args:['--autoplay-policy=no-user-gesture-required']});
 const page=await browser.newPage();const errors=[];const rows=[];
 page.on('pageerror',e=>errors.push(String(e)));
 try {
  await page.goto('http://127.0.0.1:8765');
  const box=page.getByRole('textbox',{name:'Message Echo'});await box.waitFor();
  for(let index=0;index<questions.length;index++){
   await box.fill(questions[index]);
   const next=page.waitForResponse(r=>r.url().endsWith('/api/chat')&&r.request().method()==='POST');
   const start=await page.evaluate(()=>performance.now());
   await page.getByRole('button',{name:'Send message'}).click();
   const response=await next;const body=await response.text();const req=response.request().postDataJSON();
   const frames=body.split('\n\n').filter(x=>x.includes('data: ')).map(x=>({event:x.split('\n').find(y=>y.startsWith('event: '))?.slice(7),data:JSON.parse(x.split('\n').filter(y=>y.startsWith('data: ')).map(y=>y.slice(6)).join('\n'))}));
   const segments=frames.filter(x=>x.event==='speech_segment').map(x=>x.data);
   const answer=segments.find(x=>x.kind==='answer');
   if(answer)await page.waitForFunction(name=>performance.getEntriesByName(name).length>0,`echo:${req.turn_id}:${answer.segment_id}:playback-start`,{timeout:60000});
   const marks=await page.evaluate(tid=>performance.getEntriesByType('mark').filter(x=>x.name.startsWith(`echo:${tid}:`)).map(x=>({name:x.name,time:x.startTime})),req.turn_id);
   const playback=kind=>{const s=segments.find(s=>s.kind===kind);const m=s&&marks.find(m=>m.name===`echo:${req.turn_id}:${s.segment_id}:playback-start`);return m?(m.time-start)/1000:null;};
   const row={question:questions[index],warmup:index===0,segments,marks,first_ack_audio_seconds:playback('search'),first_answer_audio_seconds:playback('answer'),events:frames,errors:[...errors]};
   rows.push(row);fs.writeFileSync(out,JSON.stringify(rows,null,2));console.log(JSON.stringify({question:row.question,first_ack_audio_seconds:row.first_ack_audio_seconds,first_answer_audio_seconds:row.first_answer_audio_seconds,segments}));
   await page.getByRole('button',{name:'■ Stop',exact:true}).click();
   await page.waitForTimeout(400);
  }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
