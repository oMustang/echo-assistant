/** Local PCM playback. Stop invalidates scheduled buffers and an in-flight fetch. */
export class PcmPlayer {
  private context: AudioContext | null = null;
  private sources = new Set<AudioBufferSourceNode>();
  private abort: AbortController | null = null;
  private generation = 0;
  private next = 0;
  async unlock() {
    this.context ??= new AudioContext();
    await this.context.resume();
  }
  stop() {
    this.generation++;
    this.abort?.abort();this.abort=null;
    for (const source of this.sources) {try {source.stop();} catch {/* Already ended. */}}
    this.sources.clear();this.next=0;
  }
  async play(url: string, rate: number, onStart: () => void) {
    const generation=this.generation;
    await this.unlock();if(generation!==this.generation)return;const context=this.context!;
    const abort=new AbortController();this.abort=abort;
    const response=await fetch(url,{signal:abort.signal});
    if(!response.ok || !response.body) throw new Error('Audio stream unavailable');
    const reader=response.body.getReader();let remainder=new Uint8Array();let first=true;
    try {
      while(generation===this.generation) {
        const {done,value}=await reader.read();if(done)break;
        const bytes=new Uint8Array(remainder.length+value.length);bytes.set(remainder);bytes.set(value,remainder.length);
        const size=bytes.length-bytes.length%2;remainder=bytes.slice(size);
        if(!size)continue;
        const buffer=context.createBuffer(1,size/2,rate);const samples=buffer.getChannelData(0);const view=new DataView(bytes.buffer);
        for(let i=0;i<samples.length;i++)samples[i]=view.getInt16(i*2,true)/32768;
        if(generation!==this.generation)break;
        const source=context.createBufferSource();source.buffer=buffer;source.connect(context.destination);
        this.sources.add(source);source.onended=()=>this.sources.delete(source);
        const start=Math.max(context.currentTime+.035,this.next);source.start(start);this.next=start+buffer.duration;
        if(first){first=false;setTimeout(()=>{if(generation===this.generation)onStart();},Math.max(0,(start-context.currentTime)*1000));}
        // Bounded scheduling: don't queue an entire long response ahead of interruption.
        while(this.next-context.currentTime>1 && generation===this.generation)await new Promise(r=>setTimeout(r,20));
      }
      while(this.sources.size && generation===this.generation)await new Promise(r=>setTimeout(r,20));
    } finally {await reader.cancel().catch(()=>{});if(this.abort===abort)this.abort=null;}
  }
  close(){this.stop();void this.context?.close();this.context=null;}
}

type MicCallbacks = {
  interrupt: () => void;
  partial: (text: string) => void;
  final: (text: string, metrics: Record<string,number>) => void;
  state: (state: string) => void;
  error: (message: string) => void;
};
export class ConversationMic {
  private socket: WebSocket | null=null;
  private vad: import('@ricky0123/vad-web').MicVAD | null=null;
  private stopped=false;
  private active=false;
  private id='';
  private accepted='';
  private frames:Float32Array[]=[];
  private pre:Float32Array[]=[];
  private endTime=0;
  private samples=0;
  constructor(private callbacks:MicCallbacks){}
  async start(){
    this.stopped=false;
    const {MicVAD}=await import('@ricky0123/vad-web');
    const socket=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/api/listen`);
    this.socket=socket;
    await new Promise<void>((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error('Speech recognition did not become ready.')),60000);
      socket.onerror=()=>{clearTimeout(timer);reject(new Error('Speech connection failed'));};
      socket.onmessage=e=>{
        const event=JSON.parse(e.data);
        if(event.type==='ready'){clearTimeout(timer);resolve();}
        else if(event.type==='error'){clearTimeout(timer);reject(new Error(event.message));this.callbacks.error(event.message);}
        else this.receive(event);
      };
      socket.onclose=()=>{clearTimeout(timer);reject(new Error('Speech connection closed'));if(!this.stopped)this.callbacks.error('Speech connection closed. Turn conversation mode off and on to retry.');};
    });
    if(this.stopped){socket.close();return;}
    this.vad=await MicVAD.new({model:'v5',baseAssetPath:'/vad/',onnxWASMBasePath:'/vad/',startOnLoad:false,
      ortConfig:(ort)=>{ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;},
      positiveSpeechThreshold:.65,negativeSpeechThreshold:.4,redemptionMs:1000,preSpeechPadMs:320,minSpeechMs:160,
      submitUserSpeechOnPause:false,
      onFrameProcessed:(_probability,frame)=>{
        if(this.stopped)return;
        if(this.active){this.frames.push(frame.slice());this.samples+=frame.length;
          if(this.samples>16000*60){this.callbacks.error('Utterance exceeds 60 seconds');void this.stop();return;}
          if(this.frames.length>=4)this.flush();
        }else{this.pre.push(frame.slice());if(this.pre.length>10)this.pre.shift();}
      },
      onSpeechStart:()=>{
        if(this.stopped)return;
        this.id=crypto.randomUUID();this.active=true;this.samples=0;this.frames=this.pre.splice(0);
        socket.send(JSON.stringify({type:'start',id:this.id}));this.flush();
      },
      onSpeechRealStart:()=>{
        if(this.stopped)return;
        this.accepted=this.id;performance.mark('echo:mic:speech-confirmed');
        this.callbacks.interrupt();this.callbacks.state('listening');
      },
      onVADMisfire:()=>{if(this.stopped)return;this.active=false;this.frames=[];socket.send(JSON.stringify({type:'cancel'}));},
      onSpeechEnd:()=>{
        if(this.stopped)return;
        this.flush();this.active=false;this.endTime=performance.now();performance.mark('echo:mic:endpoint');
        socket.send(JSON.stringify({type:'end'}));this.callbacks.state('finishing transcription');
      },
    });
    if(this.stopped){await this.vad.destroy();return;}
    await this.vad.start();this.callbacks.state('listening');
  }
  private receive(event:any){
    if(this.stopped || event.id!==this.accepted || event.id!==this.id)return;
    if(event.type==='partial')this.callbacks.partial(event.text);
    if(event.type==='final' && event.id===this.id && !this.active){
      performance.mark('echo:mic:final');
      this.accepted='';
      if(event.text.trim())this.callbacks.final(event.text,{asr_finalize_seconds:event.finalize_seconds,
        endpoint_to_text_seconds:(performance.now()-this.endTime)/1000,recording_seconds:event.duration});
      else this.callbacks.state('listening');
    }
  }
  private flush(){
    if(!this.frames.length || this.socket?.readyState!==WebSocket.OPEN)return;
    if(this.socket.bufferedAmount>128000){this.callbacks.error('Speech recognition is falling behind.');void this.stop();return;}
    const count=this.frames.reduce((n,f)=>n+f.length,0);const pcm=new Float32Array(count);let at=0;
    for(const frame of this.frames){pcm.set(frame,at);at+=frame.length;}this.frames=[];
    for(let offset=0;offset<pcm.length;offset+=2048)this.socket.send(pcm.slice(offset,offset+2048).buffer);
  }
  async stop(){this.stopped=true;this.active=false;this.accepted='';this.socket?.close();this.socket=null;
    await this.vad?.destroy();this.vad=null;this.frames=[];this.pre=[];}
}
