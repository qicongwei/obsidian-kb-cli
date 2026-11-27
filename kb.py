#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb.py —— 个人知识库自动化入口

Obsidian 主库：由环境变量 KB_VAULT 指定，默认取脚本同级的 vault/ 目录
Notion 镜像：  由 WorkBuddy 通过 MCP 完成，本脚本负责生成"待同步清单"

用法：
    python kb.py conv   --title "标题" [--topic 07_对话精华] [--project X]
    python kb.py card   --path "C:\\某文件.pdf" [--topic 05_学习笔记] [--title 自定义标题]
    python kb.py output --title "标题" --path "D:\\某报告.html" [--topic 03_科研项目]
    python kb.py index                      重建九大主题索引
    python kb.py stats                      统计
    python kb.py pending                    输出待镜像到 Notion 的条目（JSON）
    python kb.py mark --file "..." --id xxx --url xxx    回写 Notion 信息
    python kb.py open                       打印库路径
"""

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VAULT = Path(os.environ.get("KB_VAULT", str(Path(__file__).resolve().parent / "vault")))
TOPICS = [
    "01_个人档案", "02_职业发展", "03_科研项目", "04_开发项目", "05_学习笔记",
    "06_环境档案", "07_对话精华", "08_路径索引", "09_资产索引",
]
DEFAULT_TOPIC = {
    "conv": "07_对话精华",
    "card": "05_学习笔记",
    "output": "03_科研项目",
}
TEMPLATE_MAP = {"conv": "对话沉淀.md", "card": "资料卡片.md", "output": "产出物登记.md"}
DIR_MAP = {"conv": "10_主题/07_对话精华", "card": "20_资料卡片", "output": "30_产出物"}
ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n]')


# ---------- 工具 ----------

def die(msg: str):
    print(f"[错误] {msg}", file=sys.stderr)
    sys.exit(1)


def safe_name(name: str, maxlen: int = 80) -> str:
    name = ILLEGAL.sub("-", str(name)).strip(" .")
    name = re.sub(r"\s+", " ", name)
    return name[:maxlen] or "未命名"


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024.0
    return f"{n:.1f} GB"


def sha8(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def unique_path(p: Path) -> Path:
    if not p.exists():
        return p
    stem, suf, i = p.stem, p.suffix, 2
    while True:
        cand = p.with_name(f"{stem} ({i}){suf}")
        if not cand.exists():
            return cand
        i += 1


def yaml_val(v) -> str:
    """输出安全的 YAML 标量。

    Windows 路径含反斜杠，双引号 YAML 字符串会把 \\6 \\0 当转义序列导致
    Obsidian 解析 frontmatter 失败，因此含反斜杠一律走单引号。
    """
    if v is None or v == "":
        return ""
    s = str(v)
    # 单引号安全（仅需 '' 转义单引号）；但字符串本身含 ' 时退回双引号
    if "'" not in s:
        if "\\" in s or re.search(r'[:#\[\]{}&*!|>%@`,]', s) or s != s.strip():
            return "'" + s + "'"
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render(tpl_text: str, mapping: dict) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    out = tpl_text.replace("{{date:YYYY-MM-DD}}", today).replace("{{date}}", today)
    for k, v in mapping.items():
        out = out.replace("{{" + k + "}}", "" if v is None else str(v))
    return out


def set_fm_field(text: str, key: str, value: str) -> str:
    """在 frontmatter 中设置字段值（存在则替换，不存在则追加）"""
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    if end == -1:
        return text
    head, rest = text[:end], text[end:]
    pat = re.compile(rf"^{re.escape(key)}:.*$", re.M)
    line = f"{key}: {value}"
    if pat.search(head):
        # 用函数式替换，避免 value 里的反斜杠被当作正则组引用
        head = pat.sub(lambda _m: line, head, count=1)
    else:
        head = head.rstrip("\n") + "\n" + line
    return head + rest


def load_template(kind: str) -> str:
    tpl = VAULT / "80_模板" / TEMPLATE_MAP[kind]
    if not tpl.exists():
        die(f"模板缺失：{tpl}")
    return tpl.read_text(encoding="utf-8")


# ---------- 创建 ----------

def cmd_conv(args):
    topic = args.topic or DEFAULT_TOPIC["conv"]
    if topic not in TOPICS:
        die(f"topic 必须是以下之一：{', '.join(TOPICS)}")
    month = datetime.now().strftime("%Y-%m")
    target_dir = VAULT / "10_主题" / topic / month
    target_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{datetime.now():%Y-%m-%d} {safe_name(args.title)}.md"
    path = unique_path(target_dir / fname)
    body = render(load_template("conv"), {"title": args.title})
    body = set_fm_field(body, "topic", f'"{topic}"')
    if args.project:
        body = set_fm_field(body, "project", yaml_val(args.project))
    path.write_text(body, encoding="utf-8")
    print(f"[OK] 对话沉淀已建：{path}")
    return path


def cmd_card(args):
    src = Path(args.path)
    if not src.exists():
        die(f"源文件不存在：{src}")
    topic = args.topic or DEFAULT_TOPIC["card"]
    if topic not in TOPICS:
        die(f"topic 必须是以下之一：{', '.join(TOPICS)}")
    title = args.title or src.stem
    path = unique_path(VAULT / "20_资料卡片" / f"{safe_name(title)}.md")
    st = src.stat()
    body = render(load_template("card"), {"title": title})
    body = set_fm_field(body, "topic", f'"{topic}"')
    body = set_fm_field(body, "source_path", yaml_val(str(src)))
    body = set_fm_field(body, "source_size", human_size(st.st_size))
    body = set_fm_field(body, "source_mtime", datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d"))
    path.write_text(body, encoding="utf-8")
    print(f"[OK] 资料卡片已建：{path}")
    print(f"     源文件 {human_size(st.st_size)} · 修改于 {datetime.fromtimestamp(st.st_mtime):%Y-%m-%d}")
    return path


def cmd_output(args):
    src = Path(args.path) if args.path else None
    if src and not src.exists():
        die(f"找不到产出文件：{src}")
    topic = args.topic or DEFAULT_TOPIC["output"]
    if topic not in TOPICS:
        die(f"topic 必须是以下之一：{', '.join(TOPICS)}")
    path = unique_path(VAULT / "30_产出物" / f"{datetime.now():%Y-%m-%d} {safe_name(args.title)}.md")
    body = render(load_template("output"), {"title": args.title})
    body = set_fm_field(body, "topic", f'"{topic}"')
    if src:
        body = set_fm_field(body, "file_path", yaml_val(str(src)))
    if args.project:
        body = set_fm_field(body, "project", yaml_val(args.project))
    path.write_text(body, encoding="utf-8")
    print(f"[OK] 产出物已登记：{path}")
    return path


# ---------- 元数据读写 ----------

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def read_fm(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        return {}
    m = FM_RE.match(text)
    if not m:
        return {}
    data, cur_list = {}, None
    for raw in m.group(1).splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith("  - ") or raw.startswith("- "):
            if cur_list is not None:
                data[cur_list].append(raw.strip()[2:].strip())
            continue
        if ":" in raw:
            k, _, v = raw.partition(":")
            k, v = k.strip(), v.strip()
            if v == "":
                data[k] = []
                cur_list = k
            else:
                data[k] = v.strip('"').strip("'")
                cur_list = None
    return data


def iter_notes():
    """遍历所有知识条目（排除系统与模板与主题主页自身）"""
    for sub in ("10_主题", "20_资料卡片", "30_产出物", "00_收集箱"):
        base = VAULT / sub
        if not base.exists():
            continue
        for p in sorted(base.rglob("*.md")):
            rel = p.relative_to(VAULT)
            if rel.parts[0] == "10_主题" and len(rel.parts) == 3 and p.stem == rel.parts[1]:
                continue  # 主题主页本身
            yield p


def cmd_mark(args):
    p = Path(args.file)
    if not p.is_absolute():
        p = VAULT / args.file
    if not p.exists():
        die(f"文件不存在：{p}")
    text = p.read_text(encoding="utf-8")
    if args.id:
        text = set_fm_field(text, "notion_id", yaml_val(args.id))
    if args.url:
        text = set_fm_field(text, "notion_url", yaml_val(args.url))
    text = set_fm_field(text, "updated", datetime.now().strftime("%Y-%m-%d"))
    p.write_text(text, encoding="utf-8")
    print(f"[OK] 已回写 Notion 信息：{p.name}")


# ---------- 索引与统计 ----------

def cmd_index(_args):
    """按 topic 归集所有条目，写回各主题主页。

    物理上条目分散在 10_主题 / 20_资料卡片 / 30_产出物，
    逻辑上按 frontmatter 的 topic 字段汇总到对应主题主页。
    """
    buckets = {t: {"note": [], "moc": [], "card": [], "output": []} for t in TOPICS}
    for p in iter_notes():
        fm = read_fm(p)
        topic = (fm.get("topic") or "").strip("\"'")
        if topic not in buckets:
            continue
        kind = fm.get("type", "note")
        key = {"source": "card", "output": "output", "moc": "moc"}.get(kind, "note")
        # 只有直接挂在主题下的 MOC 才进主题页；下级的 MOC 由上层 MOC 自己列
        if key == "moc" and (fm.get("parent") or "").strip("\"'") != topic:
            continue
        # 已归入子主题的卡片下移到 MOC 页，避免主题页变成上千条的长列表
        if key == "card" and (fm.get("moc") or "").strip("\"'"):
            continue
        buckets[topic][key].append(p)

    total = 0
    for topic in TOPICS:
        tdir = VAULT / "10_主题" / topic
        main = tdir / f"{topic}.md"
        if not main.exists():
            continue
        b = buckets[topic]
        sections = []
        if b["moc"]:
            lines = []
            for p in sorted(b["moc"]):
                lines.append(f"- 📁 [[{p.stem}]]")
            sections.append("### 子主题（第二层）\n" + "\n".join(lines))
        if b["note"]:
            lines = []
            for p in sorted(b["note"]):
                rel_month = p.parent.name if re.match(r"\d{4}-\d{2}$", p.parent.name) else ""
                prefix = f"{rel_month} · " if rel_month else ""
                lines.append(f"- 💬 {prefix}[[{p.stem}]]")
            sections.append("### 笔记\n" + "\n".join(lines))
        if b["card"]:
            sections.append("### 资料卡片\n" + "\n".join(f"- 📄 [[{p.stem}]]" for p in sorted(b["card"])))
        if b["output"]:
            sections.append("### 产出物\n" + "\n".join(f"- 📦 [[{p.stem}]]" for p in sorted(b["output"])))

        block = "\n\n".join(sections) if sections else "_暂无条目_"
        n = sum(len(v) for v in b.values())
        total += n

        text = main.read_text(encoding="utf-8")
        text = re.sub(
            r"<!-- INDEX_START -->.*?<!-- INDEX_END -->",
            lambda _m: f"<!-- INDEX_START -->\n{block}\n<!-- INDEX_END -->",
            text, flags=re.S,
        )
        main.write_text(text, encoding="utf-8")
        print(f"[INDEX] {topic}: {n} 条")

    # 资料卡片与产出物各建一个总览
    for sub, title in (("20_资料卡片", "资料卡片总览"), ("30_产出物", "产出物总览")):
        base = VAULT / sub
        if not base.exists():
            continue
        files = sorted(base.rglob("*.md"))
        lines = []
        for p in files:
            fm = read_fm(p)
            topic = (fm.get("topic") or "").strip("\"'")
            lines.append(f"- [[{p.stem}]]  ·  {topic}" if topic else f"- [[{p.stem}]]")
        out = VAULT / "90_系统" / f"{title}.md"
        head = (
            f"---\ntitle: {title}\ntype: system\ntopic: \"90_系统\"\n"
            f"created: 2026-11-01\nupdated: {datetime.now():%Y-%m-%d}\n"
            f"tags:\n  - 系统/索引\nstatus: active\n---\n\n# {title}\n\n"
            f"共 {len(files)} 条。\n\n"
        )
        out.write_text(head + ("\n".join(lines) or "_暂无条目_") + "\n", encoding="utf-8")
        print(f"[INDEX] {title}: {len(files)} 条")
    print(f"[完成] 条目合计 {total} 条")


def cmd_stats(_args):
    print(f"知识库：{VAULT}")
    print("-" * 52)
    grand = 0
    for sub in ("00_收集箱", "10_主题", "20_资料卡片", "30_产出物"):
        base = VAULT / sub
        n = len(list(base.rglob("*.md"))) if base.exists() else 0
        if sub == "10_主题":
            n -= len(TOPICS)  # 扣掉主题主页
        grand += n
        print(f"  {sub:<14} {n:>4} 条")
    all_notes = list(iter_notes())
    fms = [read_fm(p) for p in all_notes]
    synced = sum(1 for f in fms if f.get("notion_id"))
    listed = sum(1 for f in fms if f.get("notion_list") and not f.get("notion_id"))
    print("-" * 52)
    print(f"  条目合计       {grand:>4}")
    print(f"  独立页镜像     {synced:>4}")
    print(f"  清单页覆盖     {listed:>4}")
    print(f"  待镜像         {len(all_notes) - synced - listed:>4}")


def cmd_pending(_args):
    out = []
    for p in iter_notes():
        fm = read_fm(p)
        if fm.get("notion_id") or fm.get("notion_list"):
            continue
        if fm.get("type") == "system":
            continue
        out.append({
            "file": str(p.relative_to(VAULT)),
            "title": fm.get("title") or p.stem,
            "type": fm.get("type", "note"),
            "topic": (fm.get("topic") or "").strip('"'),
            "created": fm.get("created", ""),
            "project": fm.get("project", ""),
        })
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"[待镜像] {len(out)} 条", file=sys.stderr)


def cmd_open(_args):
    print(VAULT)
    if VAULT.exists():
        os.startfile(str(VAULT)) if hasattr(os, "startfile") else None


# ---------- 入口 ----------

def main():
    if not VAULT.exists():
        die(f"知识库路径不存在：{VAULT}")
    ap = argparse.ArgumentParser(prog="kb.py", description="个人知识库自动化入口")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("conv", help="新建对话沉淀")
    p.add_argument("--title", required=True)
    p.add_argument("--topic", default=None)
    p.add_argument("--project", default=None)
    p.set_defaults(func=cmd_conv)

    p = sub.add_parser("card", help="从文件建资料卡片")
    p.add_argument("--path", required=True)
    p.add_argument("--topic", default=None)
    p.add_argument("--title", default=None)
    p.set_defaults(func=cmd_card)

    p = sub.add_parser("output", help="登记产出物")
    p.add_argument("--title", required=True)
    p.add_argument("--path", default=None)
    p.add_argument("--topic", default=None)
    p.add_argument("--project", default=None)
    p.set_defaults(func=cmd_output)

    p = sub.add_parser("mark", help="回写 Notion 信息")
    p.add_argument("--file", required=True)
    p.add_argument("--id", default=None)
    p.add_argument("--url", default=None)
    p.set_defaults(func=cmd_mark)

    sub.add_parser("index", help="重建索引").set_defaults(func=cmd_index)
    sub.add_parser("stats", help="统计").set_defaults(func=cmd_stats)
    sub.add_parser("pending", help="待镜像清单(JSON)").set_defaults(func=cmd_pending)
    sub.add_parser("open", help="打印库路径").set_defaults(func=cmd_open)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
