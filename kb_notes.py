#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb_notes.py —— 把散落在电脑里的现成 Markdown 笔记迁入知识库

不是建索引卡，是把笔记正文原样搬进来并补 frontmatter。
幂等：目标已存在则跳过。

用法：
    python kb_notes.py --src "Q:\\某目录" --dst "02_职业发展/CDA 备考" \
        --topic 02_职业发展 --tags CDA 备考 --dry-run
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))
from kb import VAULT, safe_name, yaml_val

SKIP_NAMES = {"MEMORY.md", "AGENTS.md", "README.md", "CLAUDE.md"}


def extract_h1(text: str) -> tuple[str, str]:
    """去掉首个 H1 并返回 (标题, 剩余正文)"""
    m = re.match(r"\A\s*#\s+(.+?)\s*\n", text)
    if m:
        return m.group(1).strip(), text[m.end():].lstrip("\n")
    return "", text


def build(src: Path, topic: str, tags: list, rel_src: str) -> str:
    raw = src.read_text(encoding="utf-8", errors="replace")
    h1, body = extract_h1(raw)
    title = h1 or src.stem.replace("_", " ")
    today = datetime.now().strftime("%Y-%m-%d")
    tag_lines = "\n".join(f"  - {t}" for t in tags)
    return f"""---
title: {yaml_val(title)}
type: note
topic: "{topic}"
created: {today}
updated: {today}
tags:
{tag_lines}
source_path: {yaml_val(str(src))}
notion_id: 
notion_url: 
status: active
---

# {title}

> 迁自 `{rel_src}`，正文保持原样，未做改写。

{body}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=None, help="源目录")
    ap.add_argument("--files", nargs="*", default=None, help="直接指定若干文件的绝对路径")
    ap.add_argument("--dst", required=True, help="相对 10_主题/ 的路径，如 02_职业发展/CDA 备考")
    ap.add_argument("--topic", required=True)
    ap.add_argument("--tags", nargs="*", default=[])
    ap.add_argument("--only", nargs="*", default=None, help="只迁指定文件名（不含扩展名）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    dst_dir = VAULT / "10_主题" / args.dst
    if args.files:
        files = [Path(f) for f in args.files]
        for f in files:
            if not f.exists():
                print(f"[错误] 文件不存在：{f}")
                sys.exit(1)
    else:
        if not args.src:
            print("[错误] 需要 --src 或 --files")
            sys.exit(1)
        src_dir = Path(args.src)
        if not src_dir.exists():
            print(f"[错误] 源目录不存在：{src_dir}")
            sys.exit(1)
        files = sorted([p for p in src_dir.glob("*.md")
                        if p.name not in SKIP_NAMES and not p.name.startswith(".")])
        if args.only:
            files = [f for f in files if f.stem in args.only]

    print(f"待迁 {len(files)} 篇 markdown")
    if not args.dry_run:
        dst_dir.mkdir(parents=True, exist_ok=True)

    made = skipped = 0
    for f in files:
        target = dst_dir / f"{safe_name(f.stem, 80)}.md"
        if target.exists():
            print(f"  [跳过] 已存在 {target.name}")
            skipped += 1
            continue
        if args.dry_run:
            print(f"  [将迁入] {f.name} → {args.dst}/{target.name}")
            continue
        rel_src = str(f).replace("\\", "/")
        target.write_text(build(f, args.topic, args.tags, rel_src), encoding="utf-8")
        print(f"  [迁入] {f.name}")
        made += 1

    print(f"\n{'[dry-run] ' if args.dry_run else ''}迁入 {made} 篇，跳过 {skipped} 篇")


if __name__ == "__main__":
    main()
