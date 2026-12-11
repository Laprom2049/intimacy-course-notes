import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sherpa_transcribe import load_wav, split_silence, SR
import sherpa_onnx
HERE=os.path.dirname(os.path.abspath(__file__))
rec=sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer=os.path.join(HERE,"models/paraformer/model.int8.onnx"),
    tokens=os.path.join(HERE,"models/paraformer/tokens.txt"),
    num_threads=10, sample_rate=SR, feature_dim=80, decoding_method="greedy_search", debug=False)
pun=sherpa_onnx.OfflinePunctuationModel(ct_transformer=os.path.join(HERE,"models/punct/model.onnx"), num_threads=4)
wav=load_wav(os.path.join(HERE,"sample3min.wav")); chunks=split_silence(wav,25.0)
streams=[rec.create_stream() for _ in chunks]
for s,(a,b) in zip(streams,chunks): s.accept_waveform(SR,wav[a:b])
t0=time.time(); rec.decode_streams(streams); el=time.time()-t0
tp=time.time(); outs=[]
for s in streams:
    raw=(s.result.text or "").strip()
    outs.append(pun.add_punctuation(raw) if raw else "")
ep=time.time()-tp
txt="".join(outs)
open(os.path.join(HERE,"sample_paraformer_punct.txt"),"w",encoding="utf-8").write(
    f"decode {el:.1f}s ({180/el:.1f}x)  punct {ep:.1f}s\n\n"+txt)
print(f"decode {el:.1f}s ({180/el:.1f}x), punct {ep:.1f}s, chars={len(txt)}")
