# -*- coding: utf-8 -*-
"""
批量语音转写：faster-whisper (CTranslate2, CPU int8)
- 可断点续跑（已完成的 .json 自动跳过）
- 输出每课：segments JSON / SRT / 纯文本
用法：
  python transcribe.py --model models/medium --threads 10
  python transcribe.py --model models/medium --only VIP16
"""
import os, sys, json, time, argparse, traceback

ROOT = r"D:\3学习类\亲密关系视频资料"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "raw")
LOG = os.path.join(HERE, "transcribe.log")

# 课程领域提示词：帮助模型稳定输出术语
PROMPT = "以下是中文情感与沟通课程的课堂讲解，涉及吸引力、框架、聊天话术、约会、联系感、需求感、情绪价值等内容。"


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.path.join(HERE, "models/medium"))
    ap.add_argument("--threads", type=int, default=10)
    ap.add_argument("--beam", type=int, default=5)
    ap.add_argument("--only", default="", help="只处理路径中含该子串的文件")
    ap.add_argument("--tag", default="", help="输出文件名前缀标记（不同模型对照用）")
    args = ap.parse_args()

    from faster_whisper import WhisperModel
    os.makedirs(OUT, exist_ok=True)
    t0 = time.time()
    log(f"加载模型 {args.model}")
    model = WhisperModel(args.model, device="cpu", compute_type="int8",
                         cpu_threads=args.threads, num_workers=1)
    log(f"模型就绪，耗时 {time.time()-t0:.1f}s")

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
            segments, info = model.transcribe(
                path,
                language="zh",
                beam_size=args.beam,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500, speech_pad_ms=200),
                condition_on_previous_text=False,
                initial_prompt=PROMPT,
                no_speech_threshold=0.6,
                compression_ratio_threshold=2.4,
            )
            segs = []
            text_parts = []
            for s in segments:
                txt = s.text.strip()
                if not txt:
                    continue
                segs.append(dict(start=round(s.start, 2), end=round(s.end, 2), text=txt))
                text_parts.append(txt)
                if len(segs) % 100 == 0:
                    el = time.time() - st
                    log(f"    ...{len(segs)} 段, 已到 {s.end/60:.1f} 分钟音频, 用时 {el/60:.1f} 分钟")
            dur = info.duration
            payload = dict(
                file=rel, name=stem, duration=dur,
                model=os.path.basename(os.path.normpath(args.model)),
                language=info.language, lang_prob=round(info.language_probability, 3),
                created=time.strftime("%Y-%m-%d %H:%M:%S"),
                segments=segs, text="".join(text_parts),
            )
            with open(out_json, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=1)
            # SRT
            with open(out_json[:-5] + ".srt", "w", encoding="utf-8") as f:
                for i, s in enumerate(segs, 1):
                    f.write(f"{i}\n{srt_ts(s['start'])} --> {srt_ts(s['end'])}\n{s['text']}\n\n")
            # 纯文本
            with open(out_json[:-5] + ".txt", "w", encoding="utf-8") as f:
                f.write(payload["text"])

            el = time.time() - st
            rtf = dur / el if el else 0
            log(f"    完成 {dur/60:.1f} 分钟音频 / {el/60:.1f} 分钟耗时 = {rtf:.2f}x 实时, "
                f"{len(segs)} 段, {len(payload['text'])} 字")
        except Exception as e:
            log(f"    失败：{rel} -> {e}")
            traceback.print_exc()
            continue

    log(f"全部结束，总耗时 {(time.time()-t0)/60:.1f} 分钟")


if __name__ == "__main__":
    main()
