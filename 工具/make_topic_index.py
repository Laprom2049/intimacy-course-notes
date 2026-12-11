# -*- coding: utf-8 -*-
"""
生成 00_主题索引.md：以人工整理的概念词典为锚，扫描全库定位「哪一课·哪个时间点」讲到该概念。
概念词表按课程语料实际用语整理（含同义/近义说法）。
"""
import os, re, json, glob

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = r"D:\3学习类\亲密关系视频资料\文字稿\00_主题索引.md"

TOPICS = [
    ("价值 / 自身价值", ["价值", "高价值", "低价值", "价值感"]),
    ("价值分散", ["价值分散", "分散"]),
    ("投资 / 引导投资", ["投资", "引导女人", "花时间", "花精力"]),
    ("需求 / 需求感", ["需求", "需要感", "渴望"]),
    ("付出与回馈", ["付出", "回馈", "回报"]),
    ("理所当然 / 习以为常", ["理所当然", "习以为常", "习惯"]),
    ("界限感 / 底线", ["界限", "底线", "原则性", "分寸"]),
    ("框架", ["框架", "超框架", "设定"]),
    ("吸引 / 吸引力", ["吸引"]),
    ("打压 / 否定", ["打压", "否定", "贬低"]),
    ("推拉 / 冷冻", ["推拉", "冷冻", "冷处理"]),
    ("废物测试 / 测试", ["废物测试", "测试", "考验"]),
    ("服从性 / 顺从", ["服从", "顺从", "听话"]),
    ("联系感", ["联系感", "连接感"]),
    ("情绪价值", ["情绪价值", "情绪"]),
    ("共情 / 理解对方", ["共情", "同理", "换位思考"]),
    ("倾听", ["倾听", "听她说", "聆听"]),
    ("聊天元素 / 三板斧", ["聊天元素", "三板斧", "话题", "兴趣点"]),
    ("下切", ["下切", "往下切"]),
    ("对话模式", ["对话模式", "模式"]),
    ("话术 / 台词", ["话术", "台词", "这样说", "你可以说"]),
    ("讲故事", ["讲故事", "故事"]),
    ("展示面 / 朋友圈", ["展示面", "朋友圈", "照片", "形象"]),
    ("约会", ["约会"]),
    ("升级关系 / 肢体接触", ["升级", "肢体", "牵手", "亲吻", "亲密"]),
    ("氛围 / 场景", ["氛围", "场景", "气氛"]),
    ("需求暴露 / 主动", ["主动", "暴露需求", "粘人"]),
    ("备胎 / 资源提供者", ["备胎", "资源", "跑腿", "好人"]),
    ("自信 / 心态", ["自信", "心态", "内心强大", "阳"]),
    ("信念 / 定义 / 认知", ["信念", "定义", "认知", "思维"]),
    ("改变对方 / 引导", ["引导", "改变", "影响"]),
    ("安全感", ["安全感", "不安全"]),
    ("一致性 / 言行", ["一致性", "言行", "说到做到"]),
    ("期望 / 预期管理", ["期望", "预期", "期待"]),
    ("界限测试 / 冒犯", ["冒犯", "越界"]),
    ("冷战 / 冲突", ["冷战", "冲突", "吵架", "矛盾"]),
    ("分手 / 挽回", ["分手", "挽回", "复合"]),
    ("暧昧 / 关系阶段", ["暧昧", "阶段", "普通朋友", "朋友阶段"]),
    ("吸引到联系感", ["吸引到联系感", "联系感"]),
    ("男女思维差异", ["男女思维", "男人思维", "女人思维", "男性思维", "女性思维"]),
    ("案例复盘", ["案例", "复盘", "这个例子", "举例说明"]),
]

SENT_SPLIT = re.compile(r"[。！？；!?;]")


def mmss(t):
    m, s = divmod(int(t), 60)
    return f"{m:02d}:{s:02d}"


def load_all():
    docs = []
    for fp in sorted(glob.glob(os.path.join(RAW, "*.json"))):
        d = json.load(open(fp, encoding="utf-8"))
        if d.get("segments"):
            docs.append(d)
    def key(d):
        m = re.search(r"VIP(\d+)", d["name"])
        if m:
            return (0, int(m.group(1)), d["name"])
        m2 = re.match(r"(\d+)", d["name"])
        if m2:
            return (1, int(m2.group(1)), d["name"])
        return (2, 0, d["name"])
    docs.sort(key=key)
    return docs


def short(name):
    m = re.search(r"VIP\D{0,3}(\d+)", name)
    if m:
        return f"VIP{m.group(1)}"
    m2 = re.match(r"(\d+)", name)
    if m2:
        return f"撩法{int(m2.group(1)):02d}"
    return name[:8]


def main():
    docs = load_all()
    lines = ["# 主题索引：概念 → 课程 → 时间点", "",
             "用法：先在这里定位概念出现在哪一课、哪一分钟，再打开对应文字稿跳到 `[分:秒]`，或直接回听原音。",
             "「命中句数」是该概念在全库中被提到的句子数；「涉及课程」是按课统计的分布。", "",
             "> 说明：索引基于语音转写文本做字符串匹配，课程黑话可能被听写成别的字（如人名、英文缩写），因此每个主题给了多个近义检索词。", ""]

    # 概览表
    lines += ["## 概览", "", "| 主题 | 命中句数 | 涉及课程数 | 主要分布（课号:句数） |", "|---|---|---|---|"]
    detail = []
    for topic, terms in TOPICS:
        pat = re.compile("|".join(map(re.escape, terms)))
        per_course = {}
        hits = []
        for d in docs:
            for s in d["segments"]:
                if pat.search(s["text"]):
                    per_course[d["name"]] = per_course.get(d["name"], 0) + 1
                    hits.append((d["name"], s["start"], s["text"]))
        if not hits:
            lines.append(f"| {topic} | 0 | 0 | — |")
            continue
        dist = sorted(per_course.items(), key=lambda kv: -kv[1])
        dist_s = "、".join(f"{short(n)}:{c}" for n, c in dist[:6])
        lines.append(f"| [{topic}](#{topic.replace(' ', '-').replace('/', '').replace('、', '')}) | {len(hits)} | {len(per_course)} | {dist_s} |")

        detail.append(f"## {topic}")
        detail.append("")
        detail.append(f"命中 {len(hits)} 句，覆盖 {len(per_course)} 课。")
        detail.append("")
        shown = 0
        for name in [d["name"] for d in docs if d["name"] in per_course]:
            sub = [(t, txt) for n, t, txt in hits if n == name]
            detail.append(f"- **{name}**（{len(sub)} 句）")
            for t, txt in sub[:6]:
                snippet = txt if len(txt) <= 110 else txt[:110] + "…"
                detail.append(f"  - `[{mmss(t)}]` {snippet}")
            if len(sub) > 6:
                detail.append(f"  - …另有 {len(sub)-6} 句，见该课文字稿")
            shown += 1
            if shown >= 8:
                break
        detail.append("")

    lines += ["", "---", ""] + detail
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print("写入", OUT, len(lines), "行")


if __name__ == "__main__":
    main()
