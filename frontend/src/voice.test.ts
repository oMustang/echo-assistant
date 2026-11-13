import {describe,it,expect,vi} from 'vitest';
const shared=vi.hoisted(()=>({options:null as any,destroy:vi.fn()}));
vi.mock('@ricky0123/vad-web',()=>({MicVAD:{new:async(options:any)=>{shared.options=options;return {start:async()=>{},destroy:shared.destroy};}}}));
import {ConversationMic} from './voice';
class Socket {
  static OPEN=1;static instance:Socket;
  readyState=1;bufferedAmount=0;onmessage:any;onerror:any;onclose:any;sent:any[]=[];
  constructor(){Socket.instance=this;queueMicrotask(()=>this.receive({type:'ready'}));}
  send(data:any){this.sent.push(data);}
  receive(data:any){this.onmessage?.({data:JSON.stringify(data)});}
  close(){this.readyState=3;this.onclose?.();}
}
function setup(){
 vi.stubGlobal('WebSocket',Socket);vi.stubGlobal('location',{protocol:'http:',host:'localhost:8765'});
 const callbacks={interrupt:vi.fn(),partial:vi.fn(),final:vi.fn(),state:vi.fn(),error:vi.fn()};
 return {callbacks,mic:new ConversationMic(callbacks)};
}
describe('conversational microphone turn ownership',()=>{
 it('interrupts on confirmed speech and submits one finalized transcript',async()=>{
  const {mic,callbacks}=setup();await mic.start();const o=shared.options;const ws=Socket.instance;
  o.onSpeechStart();expect(callbacks.interrupt).not.toHaveBeenCalled();o.onSpeechRealStart();expect(callbacks.interrupt).toHaveBeenCalledTimes(1);
  const id=JSON.parse(ws.sent[0]).id;o.onSpeechEnd();ws.receive({type:'final',id,text:'Hello Echo',duration:1,finalize_seconds:.02});
  ws.receive({type:'final',id,text:'duplicate'});expect(callbacks.final).toHaveBeenCalledTimes(1);
  await mic.stop();expect(shared.destroy).toHaveBeenCalled();
 });
 it('rejects stale transcripts and bounds pre-roll websocket frames',async()=>{
  const {mic,callbacks}=setup();await mic.start();const o=shared.options;const ws=Socket.instance;
  for(let i=0;i<12;i++)o.onFrameProcessed({},new Float32Array(512));
  o.onSpeechStart();o.onSpeechRealStart();const old=JSON.parse(ws.sent[0]).id;o.onSpeechEnd();
  o.onSpeechStart();o.onSpeechRealStart();ws.receive({type:'final',id:old,text:'stale'});
  expect(callbacks.final).not.toHaveBeenCalled();
  for(const item of ws.sent)if(item instanceof ArrayBuffer)expect(item.byteLength).toBeLessThanOrEqual(8192);
  await mic.stop();
 });
});
