# -*- coding: utf-8 -*-
"""
批量语音转写（sherpa-onnx，CPU）
  --engine sensevoice : SenseVoice 多语种模型，自带标点与情感/事件标签，速度快
  --engine paraformer : Paraformer-zh + CT-Transformer 标点模型
输出：raw/<课名>.json（segments 带时间戳）+ .srt + .txt，可断点续跑。
"""
import os, sys, json, time, argparse, traceback
import numpy as np

ROOT = r"D:\3学习类\亲密关系视频资料"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "raw")
LOG = os.path.join(HERE, "transcribe.log")
SR = 16000
SENT_END = "。！？；…!?;"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def srt_ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def decode_to_pcm(path, tmpdir=None):
    """把音频解码成 16k 单声道 float32 的 .raw 文件（落盘），返回 (路径, 采样点数)"""
    import av
    tmpdir = tmpdir or os.path.join(HERE, "tmp_audio")
    os.makedirs(tmpdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(tmpdir, base + ".f32")
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return out, os.path.getsize(out) // 4
    with av.open(path) as c:
        stream = c.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono", rate=SR)
        total = 0
        with open(out, "wb") as f:
            for frame in c.decode(stream):
                for fr in res.resample(frame):
                    arr = fr.to_ndarray().reshape(-1).astype(np.float32)
                    f.write(arr.tobytes())
                    total += len(arr)
            for fr in res.resample(None):
                arr = fr.to_ndarray().reshape(-1).astype(np.float32)
                f.write(arr.tobytes())
                total += len(arr)
    return out, total


class PcmSource:
    """按需从磁盘映射的 PCM，避免整段音频驻留内存"""

    def __init__(self, raw_path, n_samples):
        self.mm = np.memmap(raw_path, dtype=np.float32, mode="r")
        self.n = int(n_samples)

    def get(self, a, b):
        return np.array(self.mm[a:b], dtype=np.float32)

    def __len__(self):
        return self.n


def split_silence_src(src, win_sec=25.0, search_sec=4.0):
    n = len(src)
    step = int(win_sec * SR); search = int(search_sec * SR)
    chunks, pos = [], 0
    while pos < n:
        end = min(pos + step, n)
        if end - pos < search * 2:
            chunks.append((pos, end)); break
        a = max(pos + step - search, pos + 1)
        seg = src.get(a, end)
        hop = 160; m = len(seg) // hop
        if m > 0:
            e = np.sqrt((seg[:m * hop].reshape(m, hop) ** 2).mean(axis=1))
            cut = a + int(np.argmin(e)) * hop
        else:
            cut = end
        if cut <= pos + SR:
            cut = end
        chunks.append((pos, cut)); pos = cut
    return chunks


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
    return np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)


def split_silence(x, win_sec=25.0, search_sec=4.0):
    """按 ~win_sec 切块，切点落在窗口尾部能量最低处"""
    n = len(x); step = int(win_sec * SR); search = int(search_sec * SR)
    chunks, pos = [], 0
    while pos < n:
        end = min(pos + step, n)
        if end - pos < search * 2:
            chunks.append((pos, end)); break
        a = max(pos + step - search, pos + 1)
        seg = x[a:end]; hop = 160; m = len(seg) // hop
        if m > 0:
            e = np.sqrt((seg[:m * hop].reshape(m, hop) ** 2).mean(axis=1))
            cut = a + int(np.argmin(e)) * hop
        else:
            cut = end
        if cut <= pos + SR:
            cut = end
        chunks.append((pos, cut)); pos = cut
    return chunks


def clean_sensevoice(text):
    """去掉 SenseVoice 的 <|zh|><|NEUTRAL|><|Speech|> 等标签与 emoji"""
    import re
    t = re.sub(r"<\|[^|]*\|>", "", text)
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", t)
    return t.strip()


def sentences_from_chars(text, timestamps, t_off, chunk_end):
    """按标点切句；用 token 时间戳（若对齐）或按字数比例分配"""
    if not text:
        return []
    aligned = len(timestamps) == len(text)
    n = len(text)
    span = max(chunk_end - t_off, 0.5)
    out, buf, b_start = [], [], None
    for i, ch in enumerate(text):
        if b_start is None:
            b_start = timestamps[i] + t_off if aligned else t_off + span * i / n
        buf.append(ch)
        if ch in SENT_END and len(buf) > 1:
            s = "".join(buf).strip()
            if s:
                end = timestamps[i] + t_off if aligned else t_off + span * (i + 1) / n
                out.append([round(b_start, 2), round(end, 2), s])
            buf, b_start = [], None
    s = "".join(buf).strip()
    if len(s) > 1:
        out.append([round(b_start if b_start is not None else t_off, 2),
                    round(chunk_end, 2), s])
    return out


def build_engine(engine, threads):
    import sherpa_onnx
    if engine == "sensevoice":
        rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=os.path.join(HERE, "models/sensevoice/model.int8.onnx"),
            tokens=os.path.join(HERE, "models/sensevoice/tokens.txt"),
            num_threads=threads, use_itn=True, debug=False, language="zh",
        )
        return rec, None
    rec = sherpa_onnx.OfflineRecognizer.from_paraformer(
        paraformer=os.path.join(HERE, "models/paraformer/model.int8.onnx"),
        tokens=os.path.join(HERE, "models/paraformer/tokens.txt"),
        num_threads=threads, sample_rate=SR, feature_dim=80,
        decoding_method="greedy_search", debug=False,
    )
    punct = sherpa_onnx.OfflinePunctuation(sherpa_onnx.OfflinePunctuationConfig(
        model=sherpa_onnx.OfflinePunctuationModelConfig(
            ct_transformer=os.path.join(HERE, "models/punct/model.onnx"),
            num_threads=4, debug=False)))
    return rec, punct


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="paraformer", choices=["paraformer", "sensevoice"])
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--win", type=float, default=25.0)
    ap.add_argument("--tag", default="")
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    rec, punct = build_engine(args.engine, args.threads)
    log(f"引擎就绪：{args.engine}")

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
            rawfile, nsamp = decode_to_pcm(path)
            src = PcmSource(rawfile, nsamp)
            dur = nsamp / SR
            chunks = split_silence_src(src, args.win)
            log(f"    解码 {dur/60:.1f} 分钟音频 → {len(chunks)} 块，用时 {time.time()-st:.1f}s")
            segs = []
            for bi in range(0, len(chunks), args.batch):
                grp = chunks[bi:bi + args.batch]
                streams = [rec.create_stream() for _ in grp]
                for s, (a, b) in zip(streams, grp):
                    s.accept_waveform(SR, src.get(a, b))
                rec.decode_streams(streams)
                for s, (a, b) in zip(streams, grp):
                    raw = (s.result.text or "").strip()
                    if not raw:
                        continue
                    if args.engine == "sensevoice":
                        txt = clean_sensevoice(raw)
                    else:
                        try:
                            txt = punct.add_punctuation(raw)
                        except Exception:
                            txt = raw
                    if not txt:
                        continue
                    if not txt.endswith(tuple(SENT_END)):
                        txt += "。"
                    ts = list(getattr(s.result, "timestamps", []) or [])
                    segs.extend(sentences_from_chars(txt, ts, a / SR, b / SR))
                if (bi // args.batch + 1) % 5 == 0:
                    el = time.time() - st
                    log(f"    ...{min(bi+args.batch,len(chunks))}/{len(chunks)} 块, "
                        f"{(time.time()-st)/60:.1f} 分钟, {dur/60/((time.time()-st)/60):.2f}x")

            segs2 = [dict(start=round(s, 2), end=round(e, 2), text=t) for s, e, t in segs if t.strip()]
            text = "".join(s["text"] for s in segs2)
            payload = dict(file=rel, name=stem, duration=dur,
                           model=f"{args.engine}",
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
            log(f"    完成 {dur/60:.1f} 分钟 / {el/60:.1f} 分钟 = {dur/el:.2f}x 实时, "
                f"{len(segs2)} 句, {len(text)} 字")
        except Exception as e:
            log(f"    失败：{rel} -> {e}")
            traceback.print_exc()
            continue
    log("全部结束")


if __name__ == "__main__":
    main()
