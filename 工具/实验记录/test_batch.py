import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sherpa_transcribe import load_wav, split_silence, SR
import sherpa_onnx
HERE=os.path.dirname(os.path.abspath(__file__))
wav=load_wav(os.path.join(HERE,"sample3min.wav"))
chunks=split_silence(wav, win_sec=25.0)
for nthreads in (10,12):
    rec=sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=os.path.join(HERE,"models/paraformer/model.int8.onnx"),
        tokens=os.path.join(HERE,"models/paraformer/tokens.txt"),
        num_threads=nthreads, sample_rate=SR, feature_dim=80, decoding_method="greedy_search", debug=False)
    # 串行
    t0=time.time(); 
    for a,b in chunks:
        s=rec.create_stream(); s.accept_waveform(SR,wav[a:b]); rec.decode_stream(s)
    ser=time.time()-t0
    # 批量
    t0=time.time()
    streams=[rec.create_stream() for _ in chunks]
    for s,(a,b) in zip(streams,chunks): s.accept_waveform(SR,wav[a:b])
    rec.decode_streams(streams)
    bat=time.time()-t0
    print(f"threads={nthreads} 串行 {ser:.1f}s ({180/ser:.1f}x)  批量 {bat:.1f}s ({180/bat:.1f}x)")
