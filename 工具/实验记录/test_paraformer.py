# -*- coding: utf-8 -*-
"""Paraformer 单样本测速与质量观察（暂不接标点模型）"""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sherpa_transcribe import load_wav, split_silence, SR
import sherpa_onnx

HERE = os.path.dirname(os.path.abspath(__file__))
rec = sherpa_onnx.OfflineRecognizer.from_paraformer(
    paraformer=os.path.join(HERE, "models/paraformer/model.int8.onnx"),
    tokens=os.path.join(HERE, "models/paraformer/tokens.txt"),
    num_threads=10, sample_rate=SR, feature_dim=80,
    decoding_method="greedy_search", debug=False)

wav = load_wav(os.path.join(HERE, "sample3min.wav"))
dur = len(wav) / SR
chunks = split_silence(wav, win_sec=25.0)
t0 = time.time()
texts = []
for a, b in chunks:
    s = rec.create_stream()
    s.accept_waveform(SR, wav[a:b])
    rec.decode_stream(s)
    texts.append((s.result.text or "").strip())
el = time.time() - t0
txt = "".join(texts)
with open(os.path.join(HERE, "sample_paraformer.txt"), "w", encoding="utf-8") as f:
    f.write(f"音频 {dur:.1f}s, 解码 {len(chunks)} 块, 耗时 {el:.1f}s, RTF={el/dur:.3f} ({dur/el:.1f}x 实时)\n\n")
    for t in texts:
        f.write(t + "\n")
print(f"dur={dur:.1f}s elapsed={el:.1f}s ratio={dur/el:.1f}x chunks={len(chunks)}")
