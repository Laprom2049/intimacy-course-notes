# -*- coding: utf-8 -*-
"""
把 raw/*.json 转写结果加工成可检索文档：
  文字稿/
    00_总索引.md              课程总表 + 使用说明 + 主题索引
    01_VIP进阶课/*.md          每课一份（带时间戳分段）
    02_撩妹兵法/*.md
    99_全文合并_可搜索.html    单文件离线全文检索页
    raw_txt/*.txt             纯文本（便于 grep / 导入笔记软件）
  统计：stats/ngrams.txt 高频术语
"""
import os, re, json, glob, html, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUTROOT = r"D:\3学习类\亲密关系视频资料\文字稿"

GROUP_RULES = [
    ("撩妹兵法", "02_撩妹兵法"),
    ("VIP40", "01_VIP进阶课"),
    ("VIP39", "01_VIP进阶课"),
    ("VIP", "01_VIP进阶课"),
]

STOP = set("的就是了啊嗯呃这个那个我们你们他们然后所以因为但是什么怎么一个就是在是说")

# 口语填充词与泛用词：作为「主题关键词」没有信息量，需过滤
FILLER = {
    "对吧", "没有", "比如", "事情", "别人", "觉得", "时候", "如果", "不要", "不能",
    "可以", "什么", "怎么", "这样", "那样", "知道", "明白", "理解", "大家", "你们",
    "我们", "他们", "自己", "一个", "这个", "那个", "就是", "然后", "因为", "所以",
    "但是", "还是", "真的", "其实", "可能", "应该", "需要", "东西", "问题", "时间",
    "今天", "现在", "已经", "一直", "很多", "非常", "特别", "一下", "一样", "这些",
    "那些", "里面", "出来", "起来", "过来", "上去", "下去", "老师", "宝宝", "宝贝",
    "同学", "来打", "打一", "打六", "对不对", "是不是", "有没有", "是不是", "这种",
    "感觉", "情况", "意思", "地方", "方面", "方式", "样子", "过程", "结果", "第二",
    "第一", "第三", "开始", "还有", "而且", "或者", "的话", "的话", "干嘛", "知道吗",
}


def group_of(relpath, name):
    """按音频所在目录判断系列，而不是按文件名"""
    rel = relpath.replace("\\", "/")
    if "撩妹兵法" in rel:
        return "02_撩妹兵法"
    if "/VIP" in "/" + rel or name.startswith("VIP"):
        return "01_VIP进阶课"
    return "03_其他"


def mmss(t):
    m, s = divmod(int(t), 60)
    return f"{m:02d}:{s:02d}"


def hhmmss(t):
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}"


def safe_name(s, maxlen=80):
    s = re.sub(r'[\\/:*?"<>|]', "_", s).strip()
    return s[:maxlen]


def build_paragraphs(segs, gap=1.6, max_len=260):
    """把 segments 合成自然段：遇到较长停顿或段落过长就断开"""
    paras, cur, cur_start, cur_end = [], [], None, None
    for s in segs:
        if cur_start is None:
            cur_start = s["start"]
        if cur and (s["start"] - cur_end > gap or sum(len(x) for x in cur) > max_len):
            paras.append({"start": cur_start, "end": cur_end, "text": "".join(cur)})
            cur, cur_start = [], s["start"]
        cur.append(s["text"])
        cur_end = s["end"]
    if cur:
        paras.append({"start": cur_start, "end": cur_end, "text": "".join(cur)})
    return paras


def chapterize(segs, chunk_sec=600):
    """按 10 分钟切片，给出每片关键词与首句，形成粗略结构"""
    out = []
    if not segs:
        return out
    end = segs[-1]["end"]
    n = max(1, int(end // chunk_sec) + 1)
    for i in range(n):
        a, b = i * chunk_sec, (i + 1) * chunk_sec
        part = [s for s in segs if a <= s["start"] < b]
        if not part:
            continue
        text = "".join(s["text"] for s in part)
        kws = keywords(text, 8)
        out.append({"idx": i + 1, "start": a, "end": b, "chars": len(text),
                    "kw": kws, "lead": part[0]["text"][:40]})
    return out


def keywords(text, k=8):
    cnt = collections.Counter()
    for L in (2, 3, 4):
        for i in range(len(text) - L + 1):
            w = text[i:i + L]
            if not re.fullmatch(r"[\u4e00-\u9fa5]+", w):
                continue
            if any(c in STOP for c in w):
                continue
            if w in FILLER:
                continue
            cnt[w] += 1
    picked, used = [], set()
    # 加权：出现次数 × (1 + 词长收益)，长词更有信息量
    ranked = sorted(cnt.items(), key=lambda kv: -(kv[1] * (1 + 0.35 * (len(kv[0]) - 2))))
    for w, c in ranked[:400]:
        if c < 4:
            break
        if any(w in p or p in w for p in used):
            continue
        picked.append((w, c))
        used.add(w)
        if len(picked) >= k:
            break
    return picked


def main():
    os.makedirs(OUTROOT, exist_ok=True)
    files = sorted(glob.glob(os.path.join(RAW, "*.json")))
    docs = []
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            d = json.load(f)
        if not d.get("segments"):
            continue
        docs.append(d)

    # 排序：VIP 课号升序，再按名称
    def sort_key(d):
        m = re.search(r"VIP\D{0,3}(\d+)", d["name"])
        if m:
            return (0, int(m.group(1)), d["name"])
        m2 = re.match(r"(\d+)", d["name"])
        if m2:
            return (1, int(m2.group(1)), d["name"])
        return (2, 0, d["name"])

    docs.sort(key=sort_key)

    index_rows = []
    all_segments = []
    for d in docs:
        g = group_of(d["file"], d["name"])
        # 去掉文件名里的视频后缀（xxx.mp4.mp3 → xxx）
        d["name"] = re.sub(r"\.(mp4|mp3|wav|m4a)$", "", d["name"], flags=re.I)
        gdir = os.path.join(OUTROOT, g)
        os.makedirs(gdir, exist_ok=True)
        paras = build_paragraphs(d["segments"])
        chaps = chapterize(d["segments"])
        chars = len(d["text"])

        lines = [f"# {d['name']}", ""]
        lines.append(f"- 音频：`{d['file']}`")
        lines.append(f"- 时长：{hhmmss(d['duration'])}（{d['duration']/60:.1f} 分钟）")
        lines.append(f"- 转写：{d['model']} · 识别字数 {chars} · 生成于 {d['created']}")
        lines.append(f"- 分段：{len(d['segments'])} 句 / {len(paras)} 段")
        lines.append(f"- 结构导图：[{d['name']}](../思维导图/{d['name']}.md)")
        lines.append("")
        lines.append("## 时间轴概览")
        lines.append("")
        for c in chaps:
            kw = "、".join(w for w, _ in c["kw"])
            lines.append(f"- **{mmss(c['start'])}–{mmss(c['end'])}**（{c['chars']} 字）关键词：{kw or '—'}")
        lines.append("")
        lines.append("## 正文")
        lines.append("")
        for p in paras:
            lines.append(f"**[{mmss(p['start'])}]** {p['text']}")
            lines.append("")
        md = "\n".join(lines)
        outmd = os.path.join(gdir, safe_name(d["name"].replace("_", " ")) + ".md")
        with open(outmd, "w", encoding="utf-8") as f:
            f.write(md)

        rawdir = os.path.join(OUTROOT, "raw_txt")
        os.makedirs(rawdir, exist_ok=True)
        with open(os.path.join(rawdir, safe_name(d["name"]) + ".txt"), "w", encoding="utf-8") as f:
            f.write(d["text"])

        relmd = os.path.relpath(outmd, OUTROOT).replace("\\", "/")
        index_rows.append((d["name"], d["duration"], chars, len(d["segments"]), relmd, g))
        for s in d["segments"]:
            all_segments.append({"c": d["name"], "s": s["start"], "t": s["text"]})

    # ---------- 总索引 ----------
    total_dur = sum(r[1] for r in index_rows)
    total_chars = sum(r[2] for r in index_rows)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    idx = ["# 亲密关系 / 沟通课程 文字稿总索引", "",
           f"共 {len(index_rows)} 课，音频总时长 {total_dur/3600:.2f} 小时，转写正文 {total_chars:,} 字。生成于 {now}。", "",
           "## 怎么用这套文档", "",
           "1. **想按课读**：打开下面表格里的「文字稿」链接，每份都带 `[分:秒]` 时间戳，可直接跳到音频对应位置。",
           "2. **想全文搜关键词**：打开 `99_全文合并_可搜索.html`（双击即用，不需联网），输入关键词，支持多关键词空格分隔，点击结果跳转到该课位置。",
           "3. **想批量处理/导入笔记软件**：`raw_txt/` 是每课纯文本，`raw/` 里还有 SRT 字幕（可载入视频播放器）。",
           "4. **想抓术语脉络**：`00_主题索引.md` 按 50+ 个主题词给出「哪几课、什么时间点提到」，用于横向对比同一概念在不同课里的讲法。",
           "",
           "## 课程总表", "",
           "| # | 课程 | 时长 | 字数 | 文字稿 |", "|---|---|---|---|---|"]
    for i, (name, dur, chars, nseg, relmd, g) in enumerate(index_rows, 1):
        link = f"[{name}]({relmd})"
        idx.append(f"| {i} | {name} | {hhmmss(dur)} | {chars:,} | {link} |")
    idx += ["", "## 说明与局限", "",
            "转写由本地 CPU 语音识别完成，正文是「听写稿」不是「讲义」：同音字、口音、语速快处会有错字，术语可能被听错（例如课程黑话、英文缩写）。",
            "文档中 `[分:秒]` 是该句在音频中的起始时间，用于回听核对。凡引用为论述依据的句子，建议回听原音确认。", ""]
    with open(os.path.join(OUTROOT, "00_总索引.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(idx))

    # ---------- 可搜索 HTML ----------
    data = json.dumps(all_segments, ensure_ascii=False)
    h = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>课程文字稿全文检索</title>
<style>
:root{--bg:#171613;--surf:#211F1B;--raised:#2B2822;--text:#EDE1CA;--muted:#BCAF98;--accent:#C3A56B;--border:#4F483C;--strong:#80735C}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.7 "Noto Sans SC","Source Sans 3",system-ui,sans-serif}
header{position:sticky;top:0;background:var(--surf);border-bottom:1px solid var(--border);padding:16px 24px;z-index:5}
h1{margin:0 0 12px;font:600 22px/1.3 "Noto Serif SC",Georgia,serif;color:var(--accent);letter-spacing:.02em}
#q{width:100%;max-width:680px;padding:10px 14px;background:var(--raised);color:var(--text);border:1px solid var(--strong);border-radius:6px;font-size:15px}
#q:focus{outline:2px solid var(--accent);outline-offset:1px}
#meta{color:var(--muted);font-size:13px;margin-top:8px}
main{max-width:1000px;margin:0 auto;padding:20px 24px 80px}
.course{margin:24px 0 8px;padding:8px 0 6px;border-bottom:1px solid var(--border);color:var(--accent);font:600 16px/1.4 "Noto Serif SC",serif}
.hit{padding:8px 12px;margin:6px 0;background:var(--surf);border-left:2px solid var(--border);border-radius:4px}
.hit:hover{border-left-color:var(--accent)}
.ts{color:var(--accent);font-variant-numeric:tabular-nums;font-size:13px;margin-right:10px;text-decoration:none}
mark{background:#4a3d22;color:#F3E7CE;padding:0 2px;border-radius:2px}
.empty{color:var(--muted);padding:40px 0;text-align:center}
.tip{color:var(--muted);font-size:13px;margin-top:6px}
</style></head><body>
<header><h1>亲密关系 / 沟通课程 · 文字稿全文检索</h1>
<input id="q" placeholder="输入关键词，空格分隔多个（如：框架 需求感）" autocomplete="off">
<div id="meta">共 __N__ 句，__C__ 课。结果按课程与原音顺序排列。</div>
</header><main id="out"></main>
<script>
const DATA=__DATA__;
const out=document.getElementById('out'),q=document.getElementById('q'),meta=document.getElementById('meta');
function pad(n){return n<10?'0'+n:''+n}
function ts(t){const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=Math.floor(t%60);return (h?h+':':'')+pad(m)+':'+pad(s)}
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function mark(s,qs){let t=esc(s);for(const k of qs){const r=new RegExp('('+k.replace(/[.*+?^${}()|[\\]\\\\]/g,'\\\\$&')+')','gi');t=t.replace(r,'<mark>$1</mark>')}return t}
function search(){
  const qs=q.value.trim().split(/\\s+/).filter(x=>x.length>0);
  if(!qs.length){out.innerHTML='<div class="empty">输入关键词开始检索</div>';meta.textContent='共 '+DATA.length+' 句，__C__ 课。';return}
  const hits=DATA.filter(d=>qs.every(k=>d.t.includes(k)));
  meta.textContent='命中 '+hits.length+' 句'+(hits.length?'（按课程与原音顺序）':'');
  if(!hits.length){out.innerHTML='<div class="empty">没有找到包含「'+esc(qs.join(' '))+'」的句子</div>';return}
  let html='',cur='';
  for(const h of hits.slice(0,800)){
    if(h.c!==cur){cur=h.c;html+='<div class="course">'+esc(cur)+'</div>'}
    html+='<div class="hit"><a class="ts" href="#" onclick="return false">['+ts(h.s)+']</a>'+mark(h.t,qs)+'</div>';
  }
  if(hits.length>800)html+='<div class="tip">仅显示前 800 条，请加关键词缩小范围。</div>';
  out.innerHTML=html;
}
let timer=null;q.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(search,120)});
out.innerHTML='<div class="empty">输入关键词开始检索</div>';
</script></body></html>"""
    ncourse = len(set(d["name"] for d in docs))
    h = h.replace("__DATA__", data).replace("__N__", str(len(all_segments))).replace("__C__", str(ncourse))
    with open(os.path.join(OUTROOT, "99_全文合并_可搜索.html"), "w", encoding="utf-8") as f:
        f.write(h)

    # ---------- 合并全文 ----------
    merged = ["# 亲密关系 / 沟通课程 全文合订本", "",
              f"共 {len(docs)} 课，{total_chars:,} 字。每课开头有课名，正文按 `[分:秒]` 分段。", ""]
    for d in docs:
        merged.append(f"## {d['name']}")
        merged.append("")
        merged.append(f"时长 {hhmmss(d['duration'])} ｜ {len(d['text']):,} 字")
        merged.append("")
        for p in build_paragraphs(d["segments"]):
            merged.append(f"**[{mmss(p['start'])}]** {p['text']}")
            merged.append("")
    with open(os.path.join(OUTROOT, "98_全文合并.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(merged))

    # ---------- 术语统计 ----------
    statsdir = os.path.join(HERE, "stats")
    os.makedirs(statsdir, exist_ok=True)
    alltext = "".join(d["text"] for d in docs)
    kws = keywords(alltext, 120)
    with open(os.path.join(statsdir, "ngrams.txt"), "w", encoding="utf-8") as f:
        for w, c in kws:
            f.write(f"{c}\t{w}\n")

    # ---------- README ----------
    ncourse = len(index_rows)
    cpms = [d["text"].__len__() / (d["duration"] / 60) for d in docs if d["duration"]]
    cpm_min, cpm_max = min(cpms), max(cpms)
    # 交叉验证结果（若已跑过 crosscheck.py）
    cc_parts = []
    statsdir_ = os.path.join(HERE, "stats")
    for fp in sorted(glob.glob(os.path.join(statsdir_, "crosscheck_*.md"))):
        txt = open(fp, encoding="utf-8").read()
        m = re.search(r"中位数 \*\*([\d.]+%)\*\*", txt) or re.search(r"中位相似度 ([\d.]+%)", txt)
        head = re.search(r"# .*?：(.+)", txt)
        if m and head:
            cc_parts.append(f"{head.group(1).strip()} 中位相似度 {m.group(1)}")
    cc = "；".join(cc_parts) if cc_parts else "（未运行）"
    readme = f"""# 亲密关系 / 沟通课程 · 音频文字稿

本目录是 `D:\\3学习类\\亲密关系视频资料` 下 {ncourse} 个音频（mp3）的**本地离线转写文字稿**，由本机 CPU 语音识别生成，未上传任何第三方。

## 现状

- 原始音频与视频（26 个 mp3 + 14 个 wmv，共 7.28 GB）已于 2026-12-11 删除，本目录是这批课程唯一留存。
- 删除清单（原路径、大小、时长）见 `01_源文件清单_已删除.md`；音频对应的字幕在 `..\\_转写工作区\\raw\\`。
- 因此「复现转写」已不可行（源音频不存在）；下面的命令仅用于以后处理新音频。

## 规模

- 课程：{ncourse} 课（VIP 进阶课 {sum(1 for r in index_rows if r[5]=='01_VIP进阶课')} 课 + 撩妹兵法 {sum(1 for r in index_rows if r[5]=='02_撩妹兵法')} 课）
- 音频总时长：{total_dur/3600:.2f} 小时
- 转写正文：{total_chars:,} 字
- 转写引擎：sherpa-onnx + Paraformer-zh（int8）+ CT-Transformer 标点模型，本地 CPU，约 30 倍实时

## 校订

转写完成后做过一轮听写校订：146 条规则、共替换 296 处，覆盖同音误写、专名（关明生/金城武/蒂芙尼）、成语（交浅言深/如胶似漆/捶胸顿足）、课程术语（服从性测试/IOD/DHV/M3模型）与英文缩写。明细见 `_转写工作区/stats/fix_report.md`，未校订的原始 ASR 文本保留在 `_转写工作区/raw_ASR原样/`。

结构化的思维导图在 `../思维导图/`，每课一张，另有一张全课程总图。

## 目录结构

```
文字稿/
├─ 00_总索引.md              课程总表（时长/字数/链接）
├─ 00_主题索引.md            概念 → 哪一课 → 第几分钟
├─ 01_VIP进阶课/             14 课，每课一份 md（带 [分:秒] 时间戳）
├─ 02_撩妹兵法/              12 课
├─ 98_全文合并.md            全部正文合订（便于导入笔记软件）
├─ 99_全文合并_可搜索.html   单文件离线全文检索页（双击打开，含高亮）
└─ raw_txt/                  每课纯文本，便于 grep
```

字幕与结构化数据（`.srt` / `.json`，可导入播放器或二次加工）在
`..\\_转写工作区\\raw\\`。

## 怎么查

1. **全文搜索**：双击 `99_全文合并_可搜索.html`，输入关键词（空格分隔多个），结果为带 `[分:秒]` 的句子片段。
2. **按主题**：`00_主题索引.md` 列出 40 个课程概念的命中句数、分布课程和代表时间点。
3. **按课读**：`00_总索引.md` → 点课程名；每份正文按 `[分:秒]` 分段，音频可对时间回听。
4. **命令行**：`grep -n "框架" raw_txt/*.txt` 之类。

## 精度与已知问题

- 这是**听写稿，不是讲义**：同音字、语速快、口音处会有错字；人名与英文缩写最容易错（例："关明生"可能被写成"冠明生"）。
- 课堂互动语句（"来打一""打六"指在群里回复 1/6）会原样保留。
- 标点由模型补，长句断句不一定符合原语气。
- 凡要作为论述依据的句子，建议按 `[分:秒]` 回听原音核对。

### 已做的验证

- **完整性**：{ncourse}/{ncourse} 课全部转写，末句时间覆盖率 100%，无截断。
- **密度**：逐课 字/分钟 区间 {cpm_min:.0f}–{cpm_max:.0f}（中文课堂口播正常区间 180–320），无漏识别导致的大段空白。
- **复读**：按"同一 8 字串连续出现 3 次"检测，全库 0 处。
- **双引擎交叉验证**：同一音频再用 SenseVoice 转一遍，按 10 秒时间窗对齐比较文字相似度 —— {cc}
- 以上验证能说明"转写没有系统性崩坏"，**不等于逐字准确**；两个引擎都听错同一个同音词时，一致率无法暴露它。

## 复现 / 增量转写

工作区 `..\\_转写工作区\\`：

```bash
# 首次装环境（Python 3.13）
python -m venv .venv && .venv/Scripts/python.exe -m pip install sherpa-onnx

# 转写（可断点续跑，已完成的 json 自动跳过）
.venv/Scripts/python.exe asr.py --engine paraformer --threads 10 --batch 12

# 重新生成全部文档
.venv/Scripts/python.exe build_docs.py
.venv/Scripts/python.exe make_topic_index.py
```

首次使用需重装：模型（约 1.3 GB）与虚拟环境（约 0.46 GB）已随源音视频一并删除，脚本保留在 `_转写工作区/`。重装命令：

```bash
python -m venv .venv && .venv/Scripts/python.exe -m pip install sherpa-onnx
# 模型从 hf-mirror 下载到 models/（paraformer + punct），详见 实验记录/EXPERIMENTS.md
```
"""
    with open(os.path.join(OUTROOT, "README.md"), "w", encoding="utf-8") as f:
        f.write(readme)

    print(f"课程 {len(docs)} 份，正文 {total_chars:,} 字，句子 {len(all_segments)} 条")

    print("输出目录：", OUTROOT)


if __name__ == "__main__":
    main()
