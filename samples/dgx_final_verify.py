import asyncio, time, wave
from freefall.config import load_config
from freefall.decide import get_decider
from freefall.audio.voice import VoicePipeline
from freefall.audio.local_speech import LocalTranscription
from freefall.audio.sources import wav_chunks

async def main():
 cfg=load_config()
 print("CONFIG", "partial_every_s=",cfg.partial_every_s,"reasoning=",cfg.reasoning_effort,flush=True)
 stt=LocalTranscription(cfg.stt,cfg.stt_language)
 await stt.warm()
 dec=get_decider(cfg.decider,cfg)
 for name in ["ko1","ko-unrelated"]:
   with wave.open(rf"C:\AI-agents\freefall\samples\{name}.wav","rb") as w:
     rate=w.getframerate(); pcm=w.readframes(w.getnframes())
   pcm=bytes(rate)+pcm+bytes(rate*2*4)
   async def chunks():
     step=int(rate*.03)*2
     start=time.monotonic()
     for n,i in enumerate(range(0,len(pcm),step)):
       delay=start+n*.03-time.monotonic()
       if delay>0: await asyncio.sleep(delay)
       yield pcm[i:i+step],rate
   vp=VoicePipeline(stt=stt,decider=dec,partial_every_s=cfg.partial_every_s)
   t0=time.perf_counter()
   events=await vp.run(chunks())
   for e in events:
     print(f"WAV {name} event={e.kind} text={e.text!r} p={e.probability} stt={e.stt_ms/1000:.2f}s decide={e.decide_ms/1000:.2f}s",flush=True)
   print(f"WAV {name} failure={vp.had_final_decision_failure}",flush=True)
asyncio.run(main())