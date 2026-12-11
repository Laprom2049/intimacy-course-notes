# -*- coding: utf-8 -*-
"""
把 _drafts/ 下的大纲整理成最终思维导图文件：
  思维导图/<课名>.md    —— 大纲 + mermaid 图
  思维导图/00_总览.md    —— 全课程总图 + 课程表
"""
import os, re, glob, json, datetime

ROOT = r"D:\3学习类\亲密关系视频资料"
DRAFTS = os.path.join(ROOT, "思维导图", "_drafts")
OUT = os.path.join(ROOT, "思维导图")

BAD = re.compile(r'[（）()\[\]{}＜＞<>"“”\'‘’：:、|/\\?？!！,，.。;；~～`]')


def clean(s, limit=20):
    s = BAD.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip("-— ")
    if len(s) > limit:
        s = s[:limit]
    return s or "…"


def parse(fp):
    """返回 (课名, 主旨, [ {name, points:[{text, examples:[...]}]} ])"""
    title, main, modules = None, "", []
    cur_mod = cur_pt = None
    for raw in open(fp, encoding="utf-8").read().splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        indent = len(line) - len(line.lstrip(" "))
        body = line.strip().lstrip("-").strip()
        if body.startswith("主旨："):
            main = body[3:].strip()
        elif body.startswith("模块："):
            cur_mod = {"name": body[3:].strip(), "points": []}
            modules.append(cur_mod)
            cur_pt = None
        elif body.startswith("要点："):
            if cur_mod is None:
                continue
            cur_pt = {"text": body[3:].strip(), "examples": []}
            cur_mod["points"].append(cur_pt)
        elif body.startswith("例证："):
            if cur_pt is None:
                continue
            cur_pt["examples"].append(body[3:].strip())
        # 其他行忽略
    if not title:
        title = os.path.splitext(os.path.basename(fp))[0]
    return title, main, modules


def root_label(title):
    t = re.sub(r"^\d+【[^】]*】", "", title)
    t = re.sub(r"^VIP\D{0,3}\d+课?", "", t)
    t = re.sub(r"[（）()【】]", " ", t)
    return clean(t.strip() or title, 26)


def mermaid(title, modules, indent_level=1):
    pad = "    "
    out = ["```mermaid", "mindmap", f"{pad * indent_level}root(({root_label(title)}))"]
    for m in modules:
        out.append(f"{pad * (indent_level + 1)}{clean(m['name'], 12)}")
        for p in m["points"]:
            out.append(f"{pad * (indent_level + 2)}{clean(p['text'])}")
            for e in p["examples"][:2]:
                out.append(f"{pad * (indent_level + 3)}{clean(e)}")
    out.append("```")
    return "\n".join(out)


def outline_md(title, main, modules):
    lines = [f"# {title}", "", f"**主旨**：{main}", "", "## 结构大纲", ""]
    for m in modules:
        lines.append(f"- **{m['name']}**")
        for p in m["points"]:
            lines.append(f"  - {p['text']}")
            for e in p["examples"][:2]:
                lines.append(f"    - 〔例〕{e}")
    return lines


def sort_key(name):
    m = re.search(r"VIP\D{0,3}(\d+)", name)
    if m:
        return (0, int(m.group(1)), name)
    m2 = re.match(r"(\d+)", name)
    if m2:
        return (1, int(m2.group(1)), name)
    return (2, 0, name)


def main():
    os.makedirs(OUT, exist_ok=True)
    files = sorted(glob.glob(os.path.join(DRAFTS, "*.md")))
    docs = []
    for fp in files:
        title, main_, modules = parse(fp)
        if not modules:
            print("跳过（无模块）", os.path.basename(fp))
            continue
        docs.append((title, main_, modules))
    docs.sort(key=lambda d: sort_key(d[0]))

    for title, main_, modules in docs:
        body = outline_md(title, main_, modules) + ["", "## 思维导图", "", mermaid(title, modules), ""]
        with open(os.path.join(OUT, title + ".md"), "w", encoding="utf-8") as f:
            f.write("\n".join(body))

    # 总览
    vip = [d for d in docs if re.search(r"VIP", d[0])]
    liao = [d for d in docs if re.match(r"\d+", d[0])]
    lines = ["# 课程思维导图总览", "",
             f"共 {len(docs)} 课（VIP 进阶课 {len(vip)} 课、撩妹兵法 {len(liao)} 课）。"
             f"生成于 {datetime.datetime.now():%Y-%m-%d %H:%M}。", "",
             "每课的图与大纲在下方表格；图中节点为主张与做法，末级为例证。", "",
             "## 全课程总图", "", "```mermaid", "mindmap", "    root((亲密关系课程))"]
    for label, group in (("VIP进阶课", vip), ("撩妹兵法", liao)):
        if not group:
            continue
        lines.append(f"        {label}")
        for title, main_, modules in group:
            lines.append(f"            {clean(title, 24)}")
            if main_:
                lines.append(f"                {clean(main_, 24)}")
    lines += ["```", "", "## 课程表", "", "| # | 课程 | 主旨 | 导图 |", "|---|---|---|---|"]
    for i, (title, main_, modules) in enumerate(docs, 1):
        lines.append(f"| {i} | {title} | {main_} | [{title}.md]({title}.md) |")
    open(os.path.join(OUT, "00_总览.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"生成 {len(docs)} 张导图 + 总览")


if __name__ == "__main__":
    main()
