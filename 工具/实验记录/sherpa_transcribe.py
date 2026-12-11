# -*- coding: utf-8 -*-
"""
用 sherpa-onnx 的 Paraformer-zh（中文专用）+ CT-Transformer 标点模型做批量转写。
CPU 上比 whisper 快一个数量级，中文口播质量稳定。
输出格式与 transcribe.py 完全一致（segments JSON + SRT + txt），便于对比与复用。
"""
import os, sys, json, time, argparse, re, traceback
import numpy as np

ROOT = r"D:\3学习类\亲密关系视频资料"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "raw")
LOG = os.path.join(HERE, "transcribe.log")
SR = 16000


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def srt_ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def find_audio():
    rows = []
    for dp, dn, fn in os.walk(ROOT):
        if "_转写工作区" in dp:
            continue
        for f in fn:
            if f.lower().endswith((".mp3", ".wav", ".m4a")):
                rows.append(os.path.join(dp, f))
    return sorted(rows)


def load_wav(path):
    """用 PyAV 解码成 16k 单声道 float32"""
    import av
    with av.open(path) as c:
        stream = c.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono", rate=SR)
        chunks = []
        for frame in c.decode(stream):
            for fr in res.resample(frame):
                chunks.append(fr.to_ndarray().reshape(-1))
        for fr in res.resample(None):
            chunks.append(fr.to_ndarray().reshape(-1))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


def split_silence(x, win_sec=25.0, search_sec=4.0, min_rms=1e-4):
    """按 ~win_sec 切块，切点落在窗口尾部能量最低处，避免切断词"""
    n = len(x)
    step = int(win_sec * SR)
    search = int(search_sec * SR)
    chunks, pos = [], 0
    while pos < n:
        end = min(pos + step, n)
        if end - pos < search * 2:
            chunks.append((pos, end)); break
        a = max(pos + step - search, pos + 1)
        seg = x[a:end]
        # 10ms 帧能量
        hop = 160
        m = len(seg) // hop
        if m > 0:
            e = np.sqrt((seg[:m * hop].reshape(m, hop) ** 2).mean(axis=1))
            k = int(np.argmin(e))
            cut = a + k * hop
        else:
            cut = end
        if cut <= pos + SR:      # 兜底，避免死循环
            cut = end
        chunks.append((pos, cut))
        pos = cut
    return chunks


SENT_END = "。！？；…"


def sentences_from_tokens(text, timestamps, t_off):
    """把 token 序列按标点切句，返回 [(start, end, text)]"""
    if not text:
        return []
    out, buf, b_start, b_end = [], [], None, None
    for ch, ts in zip(text, timestamps if len(timestamps) == len(text) else [None] * len(text)):
        if b_start is None:
            b_start = ts if ts is not None else t_off
        buf.append(ch)
        if ts is not None:
            b_end = ts
        if ch in SENT_END:
            s = "".join(buf).strip()
            if len(s) > 1:
                out.append([b_start + t_off, (b_end if b_end is not None else b_start) + t_off, s])
            buf, b_start, b_end = [], None, None
    s = "".join(buf).strip()
    if len(s) > 1:
        out.append([b_start + t_off if b_start is not None else t_off,
                    (b_end if b_end is not None else b_start) + t_off, s])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threads", type=int, default=10)
    ap.add_argument("--only", default="")
    ap.add_argument("--tag", default="")
    ap.add_argument("--win", type=float, default=25.0)
    args = ap.parse_args()

    import sherpa_onnx
    os.makedirs(OUT, exist_ok=True)

    rec = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=os.path.join(HERE, "models/paraformer/model.int8.onnx"),
        tokens=os.path.join(HERE, "models/paraformer/tokens.txt"),
        num_threads=args.threads,
        sample_rate=SR, feature_dim=80,
        decoding_method="greedy_search", debug=False,
    )
    punct = sherpa_onnx.OfflinePunctuationModel(
        ct_transformer=os.path.join(HERE, "models/punct/model.onnx"),
        num_threads=4,
    )
    log("Paraformer + 标点模型就绪")

    files = find_audio()
    if args.only:
        files = [f for f in files if args.only in f]
    log(f"待处理 {len(files)} 个文件")

    for idx, path in enumerate(files, 1):
        rel = os.path.relpath(path, ROOT)
        stem = os.path.splitext(os.path.basename(path))[0]
        out_json = os.path.join(OUT, (args.tag + stem if args.tag else stem) + ".json")
        if os.path.exists(out_json):
            log(f"({idx}/{len(files)}) 跳过（已完成）：{rel}")
            continue
        log(f"({idx}/{len(files)}) 开始：{rel}")
        st = time.time()
        try:
            wav = load_wav(path)
            dur = len(wav) / SR
            log(f"    解码完成 {dur/60:.1f} 分钟音频, {time.time()-st:.1f}s")
            chunks = split_silence(wav, win_sec=args.win)
            segs = []
            for ci, (a, b) in enumerate(chunks):
                part = wav[a:b]
                stream = rec.create_stream()
                stream.accept_waveform(SR, part)
                rec.decode_stream(stream)
                r = stream.result
                raw = (r.text or "").strip()
                if not raw:
                    continue
                try:
                    txt = punct.add_punctuation(raw)
                except Exception:
                    txt = raw
                if not txt.endswith(tuple(SENT_END)):
                    txt += "。"
                segs.extend(sentences_from_tokens(txt, list(getattr(r, "timestamps", [])), a / SR))
                if (ci + 1) % 20 == 0:
                    log(f"    ...{ci+1}/{len(chunks)} 块, 音频 {b/SR/60:.1f} 分钟, 用时 {(time.time()-st)/60:.1f} 分钟")
            segs2 = [dict(start=round(s, 2), end=round(e, 2), text=t) for s, e, t in segs]
            text = "".join(s["text"] for s in segs2)
            payload = dict(file=rel, name=stem, duration=dur, model="paraformer-zh(int8)+ct-punc",
                           language="zh", lang_prob=1.0,
                           created=time.strftime("%Y-%m-%d %H:%M:%S"),
                           segments=segs2, text=text)
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
            with open(out_json[:-5] + ".srt", "w", encoding="utf-8") as f:
                for i, s in enumerate(segs2, 1):
                    f.write(f"{i}\n{srt_ts(s['start'])} --> {srt_ts(s['end'])}\n{s['text']}\n\n")
            with open(out_json[:-5] + ".txt", "w", encoding="utf-8") as f:
                f.write(text)
            el = time.time() - st
            log(f"    完成 {dur/60:.1f} 分钟音频 / {el/60:.1f} 分钟耗时 = {dur/el:.2f}x 实时, "
                f"{len(segs2)} 句, {len(text)} 字")
        except Exception as e:
            log(f"    失败：{rel} -> {e}")
            traceback.print_exc()
            continue
    log("全部结束")


if __name__ == "__main__":
    main()
