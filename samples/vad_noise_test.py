
import math, array, random
from freefall.audio.vad import EnergyVAD
from freefall.audio.ko_voice import load, apply_vad, HOOK, configure_hook, KoVoice
from freefall.audio.sources import read_wav

RATE=16000
N=int(RATE*0.03)
def tone(db, n=N, seed=None):
    rng = random.Random(seed)
    amp = 32768 * 10 ** (db/20)
    a = array.array("h")
    for k in range(n):
        a.append(int(max(-32767, min(32767, rng.gauss(0, amp)))))
    return a.tobytes()

def run(label, chunks, new):
    v = EnergyVAD(rate=RATE)
    if new: apply_vad(v, load())
    kinds=[]
    for c in chunks:
        for e in v.feed(c):
            if e.kind in ("start","end"):
                kinds.append(e.kind)
    print(label, "new" if new else "old", kinds.count("start"), "starts", kinds.count("end"), "ends")

# background -60 for 3 s, then steady noise -38 for 3 s
seq = [tone(-60, seed=i) for i in range(100)] + [tone(-38, seed=1000+i) for i in range(100)]
run("steady_-38_after_quiet", seq, False)
run("steady_-38_after_quiet", seq, True)

# short burst 150 ms of -20
burst = [tone(-60, seed=i) for i in range(100)] + [tone(-20, seed=50+i) for i in range(5)] + [tone(-60, seed=200+i) for i in range(40)]
run("burst_150ms", burst, False)
run("burst_150ms", burst, True)
burst2 = [tone(-60, seed=i) for i in range(100)] + [tone(-20, seed=50+i) for i in range(12)] + [tone(-60, seed=200+i) for i in range(40)]
run("burst_360ms", burst2, False)
run("burst_360ms", burst2, True)

# real sample after quiet
pcm, rate = read_wav(r"C:\AI-agents\freefall\samples\ko1.wav")
ch = N*2
speech=[pcm[i:i+ch] for i in range(0,len(pcm),ch)]
speech=[s+bytes(ch-len(s)) for s in speech]
seq = [tone(-60, seed=i) for i in range(60)] + speech + [tone(-60, seed=300+i) for i in range(60)]
run("sample_ko1", seq, False)
run("sample_ko1", seq, True)

# sample mixed with -38 dB noise
def mix(a, b):
    x=array.array("h"); x.frombytes(a[:len(b)])
    y=array.array("h"); y.frombytes(b[:len(a)])
    return array.array("h", [max(-32767, min(32767, p+q)) for p,q in zip(x,y)]).tobytes()
noisy=[mix(s, tone(-38, seed=700+i)) for i,s in enumerate(speech)]
seq = [tone(-38, seed=i) for i in range(100)] + noisy + [tone(-38, seed=400+i) for i in range(80)]
run("sample_in_-38_noise", seq, False)
run("sample_in_-38_noise", seq, True)

# endless noise cap
seq = [tone(-60, seed=i) for i in range(30)] + [tone(-20, seed=900+i) if (i//8)%2==0 else tone(-28, seed=950+i) for i in range(900)]
for new in (False, True):
    v=EnergyVAD(rate=RATE)
    if new: apply_vad(v, load())
    ends=[]
    t=0
    for c in seq:
        for e in v.feed(c):
            if e.kind=="end":
                ends.append(round(len(e.pcm)/2/RATE,2))
        t+=1
    print("varying_loud_25s", "new" if new else "old", "end lengths", ends[:6])
