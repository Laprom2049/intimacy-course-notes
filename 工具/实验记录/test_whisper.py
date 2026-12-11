import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from faster_whisper import WhisperModel
from sherpa_transcribe import load_wav
HERE = os.path.dirname(os.path.abspath(__file__))
wav = load_wav(os.path.join(HERE,"sample3min.wav"))
out=[]
for name in ["small"]:
    path = os.path.join(HERE,"models",name)
    t0=time.time(); m=WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=10); load=time.time()-t0
    t1=time.time()
    segs, info = m.transcribe(wav, language="zh", beam_size=5, vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500), condition_on_previous_text=False,
        initial_prompt="以下是中文情感与沟通课程的课堂讲解，涉及吸引力、框架、聊天话术、约会、联系感。")
    txts=[s.text.strip() for s in segs if s.text.strip()]
    el=time.time()-t1
    out.append(f"### {name}: load {load:.1f}s, decode {el:.1f}s, RTF={el/180:.3f}, {180/el:.1f}x realtime, {len(txts)} segs")
    out+=txts
open(os.path.join(HERE,"sample_whisper.txt"),"w",encoding="utf-8").write("\n".join(out))
print(out[0])
