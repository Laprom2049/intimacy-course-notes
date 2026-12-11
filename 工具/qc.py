# -*- coding: utf-8 -*-
"""
转写结果质检：
  1. 字/分钟 密度（课堂口播正常区间约 180–320 字/分钟）
  2. 复读循环（同一 8 字串连续重复 ≥3 次，是 ASR 典型故障）
  3. 时间覆盖（末句结束时间 / 音频时长）
  4. 空句率
输出 stats/qc_report.md
"""
import os, re, json, glob, collections

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "stats", "qc_report.md")


def main():
    rows = []
    for fp in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        d = json.load(open(fp, encoding="utf-8"))
        segs = d.get("segments") or []
        if not segs:
            rows.append(dict(name=d["name"], dur=d["duration"], chars=0, cpm=0,
                             loops=[], cover=0, empty=0, nseg=0, flag="无内容"))
            continue
        dur = d["duration"]
        text = d["text"]
        chars = len(text)
        cpm = chars / (dur / 60) if dur else 0
        cover = segs[-1]["end"] / dur if dur else 0
        empty = sum(1 for s in segs if not s["text"].strip())
        # 复读检测：连续重复子串
        loops = []
        t = text
        i = 0
        while i < len(t) - 24:
            w = t[i:i + 8]
            if w.strip() and t[i:i + 24] == w * 3:
                loops.append((round(segs[0]["start"], 0), w))
                i += 24
            else:
                i += 1
        flags = []
        if cpm < 120:
            flags.append("密度偏低")
        if cpm > 400:
            flags.append("密度偏高")
        if cover < 0.9 and dur > 60:
            flags.append(f"覆盖{cover:.0%}")
        if len(loops) > 2:
            flags.append(f"复读{len(loops)}处")
        rows.append(dict(name=d["name"], dur=dur, chars=chars, cpm=cpm, loops=loops,
                         cover=cover, empty=empty, nseg=len(segs), flag="；".join(flags)))

    lines = ["# 转写质检报告", "",
             "| 课程 | 时长 | 字数 | 字/分钟 | 句数 | 末句覆盖 | 异常 |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['name']} | {r['dur']/60:.0f}分 | {r['chars']:,} | {r['cpm']:.0f} | "
                     f"{r['nseg']} | {r['cover']:.0%} | {r['flag'] or '正常'} |")
    bad = [r for r in rows if r["flag"]]
    lines += ["", f"共 {len(rows)} 课；标记异常 {len(bad)} 课。", ""]
    if bad:
        lines += ["## 需复核的课", ""]
        for r in bad:
            lines.append(f"- **{r['name']}**：{r['flag']}")
            for t, w in r["loops"][:3]:
                lines.append(f"  - 复读片段 `{w}` @ {t:.0f}s")
        lines.append("")
    lines += ["## 判据说明", "",
              "- 字/分钟：中文课堂口播一般 180–320；低于 120 说明有大段漏识别，高于 400 多为复读或标点粘连。",
              "- 末句覆盖：转写最后一句的结束时间 ÷ 音频时长，正常应 >95%。",
              "- 复读：同一 8 字串连续出现 3 次，是 whisper 类模型的典型幻觉，Paraformer 少见但仍需检查。", ""]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"质检完成，{len(rows)} 课，异常 {len(bad)} 课 → {OUT}")


if __name__ == "__main__":
    main()
