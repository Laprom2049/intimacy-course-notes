# -*- coding: utf-8 -*-
"""
双引擎交叉验证（时间窗对齐版）
对同一音频用 SenseVoice 再转一次，与 Paraformer 结果按 10 秒时间窗拼接后比对，
避免两引擎断句长度不同造成的假分歧。结果缓存，避免重复计算。
用法：python crosscheck.py "VIP11"
"""
import os, sys, json, re, time, difflib, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import asr

RAW = os.path.join(HERE, "raw")
STATS = os.path.join(HERE, "stats")
PUNCT = re.compile(r"[，。！？；：、,.!?;:\s\u3000]")
WIN = 10.0


def norm(s):
    return PUNCT.sub("", s)


def run_sensevoice(path):
    rec, _ = asr.build_engine("sensevoice", 8)
    wav = asr.load_wav(path)
    dur = len(wav) / asr.SR
    chunks = asr.split_silence(wav, 25.0)
    segs = []
    for bi in range(0, len(chunks), 8):
        grp = chunks[bi:bi + 8]
        ss = [rec.create_stream() for _ in grp]
        for s, (a, b) in zip(ss, grp):
            s.accept_waveform(asr.SR, wav[a:b])
        rec.decode_streams(ss)
        for s, (a, b) in zip(ss, grp):
            raw = (s.result.text or "").strip()
            if not raw:
                continue
            txt = asr.clean_sensevoice(raw) or raw
            if not txt.endswith(tuple(asr.SENT_END)):
                txt += "。"
            segs.extend(asr.sentences_from_chars(txt, list(getattr(s.result, "timestamps", []) or []),
                                                 a / asr.SR, b / asr.SR))
    return segs, dur


def windows(segs, dur, win=WIN):
    """把句子按时间窗拼接：返回 {窗口序号: 文本}"""
    out = {}
    for a, b, t in segs:
        i = int(a // win)
        out.setdefault(i, []).append(t)
    m = int(dur // win) + 1
    return {i: norm("".join(out.get(i, []))) for i in range(m)}


def main():
    key = sys.argv[1] if len(sys.argv) > 1 else "VIP11"
    cands = [p for p in sorted(os.listdir(RAW)) if p.endswith(".json") and key in p]
    if not cands:
        print("没有匹配的转写结果，请先跑 asr.py"); return
    dp = json.load(open(os.path.join(RAW, cands[0]), encoding="utf-8"))
    audio = os.path.join(asr.ROOT, dp["file"])
    print("对照课程:", dp["name"])

    cache = os.path.join(STATS, f"sensevoice_{key}.json")
    if os.path.exists(cache):
        segs, dur = json.load(open(cache, encoding="utf-8"))
        print("复用缓存 SenseVoice 结果")
    else:
        t0 = time.time()
        segs, dur = run_sensevoice(audio)
        os.makedirs(STATS, exist_ok=True)
        json.dump([segs, dur], open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"SenseVoice 二次转写完成：{len(segs)} 句，{time.time()-t0:.0f}s")

    A = windows([(s["start"], s["end"], s["text"]) for s in dp["segments"]], dur)
    B = windows([tuple(x) for x in segs], dur)

    sims, pairs = [], []
    for i in sorted(set(A) & set(B)):
        a, b = A[i], B[i]
        if len(a) < 8 and len(b) < 8:
            continue
        r = difflib.SequenceMatcher(None, a, b).ratio()
        sims.append(r)
        pairs.append((i * WIN, a, b, r))

    rate = sum(1 for r in sims if r >= 0.7) / len(sims) if sims else 0
    med = statistics.median(sims) if sims else 0
    worst = sorted(pairs, key=lambda x: x[3])[:10]

    lines = [f"# 交叉验证（10 秒时间窗对齐）：{dp['name']}", "",
             f"- Paraformer 句数 {len(dp['segments'])}；SenseVoice 句数 {len(segs)}（两引擎断句长度不同，故按时间窗对齐）",
             f"- 可比时间窗 {len(sims)} 个（每窗 {WIN:.0f} 秒）",
             f"- 文本相似度：中位数 **{med:.1%}**；≥70% 的窗占 **{rate:.1%}**",
             "",
             "相似度反映两引擎在**文字层面**的一致程度；不一致主要来自口语重复、（这个/那个）、同音字与断句差异。",
             "", "## 分歧最大的 10 个时间窗", ""]
    for t, a, b, r in worst:
        m, s = divmod(int(t), 60)
        lines.append(f"- `[{m:02d}:{s:02d}]` 相似度 {r:.2f}")
        lines.append(f"  - P：{a[:160]}")
        lines.append(f"  - S：{b[:160]}")

    out = os.path.join(STATS, f"crosscheck_{key}.md")
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(f"中位相似度 {med:.1%}，≥70% 窗占比 {rate:.1%} → {out}")


if __name__ == "__main__":
    main()
