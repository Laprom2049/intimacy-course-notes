# -*- coding: utf-8 -*-
"""
最终校订：合并 6 组编辑提交的词表，去掉歧义项，加入人工复核后追加的规则，
备份一次原始 ASR 输出，然后改写 raw/*.json。
"""
import os, json, glob, shutil, datetime, collections

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
BACKUP = os.path.join(HERE, "raw_ASR原样")
DRAFTS = os.path.join(os.path.dirname(HERE), "思维导图", "_drafts")
STATS = os.path.join(HERE, "stats")

# 上下文存疑、整体替换会改错的规则：不采用
SKIP = {
    "同屏",      # 5 处含义不一，一面是镜头一面是对话同频
    "吵吵",      # 4 处里有 1 处就是「吵架」，不能整词替换
    "尼哥",      # 4 处无法确认是讲师姓氏还是口语称呼
}

# 人工复核后的裁决与补充（覆盖编辑组提交）
OVERRIDE = {
    "情绪公正": "情绪共振",
}
EXTRA = [
    ("感受公正", "感受共振", "与情绪共振并列的下一项，讲先接住对方感受"),
    ("感受共正", "感受共振", "同上，正为振的同音误写"),
    ("吵吵结束", "草草结束", "话题草草结束，与同段另一处写法一致"),
    ("吵吵的结束", "草草的结束", "同上"),
    ("情绪公振", "情绪共振", "同音混写"),
]


def collect():
    rule, why, src = {}, {}, collections.defaultdict(set)
    for fp in sorted(glob.glob(os.path.join(DRAFTS, "fixes_*.json"))):
        for it in json.load(open(fp, encoding="utf-8")):
            w, r = (it.get("wrong") or "").strip(), (it.get("right") or "").strip()
            if not w or not r or w == r or w in SKIP:
                continue
            if w in OVERRIDE:
                r = OVERRIDE[w]
            rule[w] = r
            why[w] = it.get("why", "")
            src[w].add(os.path.basename(fp))
    for w, r, y in EXTRA:
        rule[w] = r
        why.setdefault(w, y)
    return rule, why


def main():
    if not os.path.exists(BACKUP):
        shutil.copytree(RAW, BACKUP)
        print("备份原始 ASR →", BACKUP)

    rule, why = collect()
    print(f"采用规则 {len(rule)} 条（剔除歧义 {len(SKIP)} 条）")
    ordered = sorted(rule.items(), key=lambda kv: -len(kv[0]))

    hits = collections.Counter()
    files = sorted(glob.glob(os.path.join(RAW, "*.json")))
    for fp in files:
        d = json.load(open(fp, encoding="utf-8"))
        for seg in d.get("segments", []):
            s = seg["text"]
            for w, r in ordered:
                if w in s:
                    hits[w] += s.count(w)
                    s = s.replace(w, r)
            seg["text"] = s
        d["text"] = "".join(s["text"] for s in d.get("segments", []))
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    os.makedirs(STATS, exist_ok=True)
    total = sum(hits.values())
    lines = ["# 听写校订报告", "",
             f"生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             f"处理 {len(files)} 份转写；采用规则 {len(rule)} 条；实际替换 {total} 处。",
             "",
             "方法与边界：原始音频已按用户要求删除，校订只能靠上下文判断，不能回听核对。"
             "因此只收「同音误写、专名、成语、术语、英文缩写」这类可由上下文唯一确定的错误；"
             "漏字仅在能唯一确定时补齐，其余保持原样。",
             "",
             "| 错误写法 | 改为 | 替换处数 | 依据 |", "|---|---|---|---|"]
    for w, r in sorted(rule.items(), key=lambda kv: -hits.get(kv[0], 0)):
        lines.append(f"| {w} | {r} | {hits.get(w, 0)} | {why.get(w, '').replace('|', '／')} |")
    zero = [w for w in rule if hits.get(w, 0) == 0]
    if zero:
        lines += ["", "## 已收录但未命中", "",
                  "提交时按其他课程正文判断，实际在本批正文中未出现（可能拼写差异），未改动：", ""]
        lines += [f"- {w} → {rule[w]}" for w in zero]
    lines += ["", "## 弃用的规则", "",
              "- `同屏 → 同频`：5 处含义不一，一处指镜头同屏，整词替换会改错。",
              "- `吵吵 → 草草`：4 处中有 1 处本就是「吵架」，改用精确短语处理。",
              "- `尼哥 → 倪哥`：无法确认是讲师姓氏还是口语称呼，保留原样。", ""]
    open(os.path.join(STATS, "fix_report.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"替换 {total} 处；未命中 {len(zero)} 条；报告 → stats/fix_report.md")


if __name__ == "__main__":
    main()
