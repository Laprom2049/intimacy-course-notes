import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr
HERE=os.path.dirname(os.path.abspath(__file__))
wav=asr.load_wav(os.path.join(HERE,"sample3min.wav")); dur=len(wav)/asr.SR
chunks=asr.split_silence(wav, 25.0)
rep=[]
for eng in ["sensevoice","paraformer"]:
    rec,pun=asr.build_engine(eng,10)
    t0=time.time(); out=[]
    for bi in range(0,len(chunks),12):
        grp=chunks[bi:bi+12]; ss=[rec.create_stream() for _ in grp]
        for s,(a,b) in zip(ss,grp): s.accept_waveform(asr.SR,wav[a:b])
        rec.decode_streams(ss)
        for s,(a,b) in zip(ss,grp):
            raw=(s.result.text or "").strip()
            if not raw: continue
            if eng=="sensevoice": t=asr.clean_sensevoice(raw)
            else:
                try: t=pun.add_punctuation(raw)
                except Exception: t=raw
            out.append(t)
    el=time.time()-t0
    txt="".join(out)
    rep.append(f"===== {eng}: {el:.1f}s / {dur:.0f}s = {dur/el:.1f}x 实时, {len(txt)} 字 =====\n{txt}\n")
    print(eng, f"{dur/el:.1f}x", len(txt))
open(os.path.join(HERE,"compare.txt"),"w",encoding="utf-8").write("\n".join(rep))
