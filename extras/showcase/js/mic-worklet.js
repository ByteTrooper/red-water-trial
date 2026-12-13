class Frames extends AudioWorkletProcessor {
  constructor(){
    super();
    this.buf=new Int16Array(512);
    this.ref=new Int16Array(512);
    this.index=0;
  }
  process(inputs){
    const input=inputs[0][0];
    const playback=inputs[1]?.[0];
    if(input)for(let i=0;i<input.length;i++){
      const x=input[i];
      this.ref[this.index]=Math.min(1,Math.max(-1,playback?.[i]||0))*32767;
      this.buf[this.index++]=Math.min(1,Math.max(-1,x))*32767;
      if(this.index===512){
        this.port.postMessage({mic:this.buf,ref:this.ref});
        this.index=0;
      }
    }
    return true;
  }
}
registerProcessor('voice-frames',Frames);
