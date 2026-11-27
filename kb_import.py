#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb_import.py —— Q 盘存量文档批量入库

扫描白名单目录下的文档，为每份生成资料卡片（骨架 + 完整元数据）。
幂等：已存在的 source_path 会跳过，可反复运行。

用法：
    python kb_import.py --dry-run     只看会生成多少
    python kb_import.py               实际生成
    python kb_import.py --limit 50    只处理前 50 份（试跑）
"""

import argparse
import re
import os
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))
from kb import VAULT, read_fm, safe_name  # 复用主脚本的工具

DOC_EXT = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".md", ".csv"}

# 待扫描的资料目录：用环境变量 KB_SCAN_ROOTS 指定，多个用 os.pathsep 分隔
# 例（Windows）：set KB_SCAN_ROOTS=D:\资料;E:\课程
#     （Linux/macOS）：export KB_SCAN_ROOTS=~/notes:~/papers
ROOTS = [
    Path(p) for p in os.environ.get("KB_SCAN_ROOTS", "").split(os.pathsep) if p.strip()
]

# 命中即跳过的目录片段（程序库、插件、实验原始数据、聊天缓存）
EXCLUDE_PARTS = [
    "\\site-packages\\", "\\node_modules\\", "\\.venv\\", "\\__pycache__\\",
    "\\oracleJdk", "\\eeglab", "\\SUBJ\\", "\\EXCLUDE_待确认\\",
    "\\.workbuddy\\", "\\.git\\", "\\dist-info\\", "\\legal\\",
    "\\Tencent Files\\", "\\WXWork\\", "\\CodeBuddy_Workspace\\",
]

TOPIC_RULES = [
    (r"40_个人成长[\\/]CDA", "02_职业发展"),
    (r"40_个人成长[\\/]个人简历", "02_职业发展"),
    (r"40_个人成长[\\/]Extracurricular", "02_职业发展"),
    (r"30_Projects[\\/]Competitions", "02_职业发展"),
    (r"20_科研实验", "03_科研项目"),
    (r"30_Projects[\\/]Java课程设计", "04_开发项目"),
    (r"30_Projects[\\/]个人项目集", "04_开发项目"),
    (r"10_学习课程", "05_学习笔记"),
    (r"40_个人成长[\\/]Miscellaneous", "05_学习笔记"),
    (r"40_个人成长[\\/]26英格科技培训", "05_学习笔记"),
    (r"00_Inbox[\\/]系统重装备份", "06_环境档案"),
]

CARD_DIR = VAULT / "20_资料卡片"


def topic_for(path: Path) -> str:
    s = str(path)
    for pat, topic in TOPIC_RULES:
        if re.search(pat, s):
            return topic
    return "05_学习笔记"


def kind_label(ext: str) -> str:
    return {
        ".pdf": "PDF 文档", ".docx": "Word 文档", ".doc": "Word 文档（旧格式）",
        ".pptx": "PowerPoint 演示", ".ppt": "PowerPoint 演示（旧格式）",
        ".xlsx": "Excel 表格", ".xls": "Excel 表格（旧格式）",
        ".md": "Markdown 笔记", ".csv": "CSV 数据表",
    }.get(ext, "文件")


def human(n: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024.0
    return f"{n:.1f} GB"


def collect():
    files, seen = [], set()
    for root in ROOTS:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if not p.is_file():
                continue
            if p.suffix.lower() not in DOC_EXT:
                continue
            s = str(p)
            if any(x in s for x in EXCLUDE_PARTS):
                continue
            if p.name.startswith("~$") or p.name.startswith("._"):
                continue
            key = s.lower()
            if key in seen:
                continue
            seen.add(key)
            files.append(p)
    return sorted(files)


def existing_sources() -> set:
    got = set()
    if not CARD_DIR.exists():
        return got
    for p in CARD_DIR.rglob("*.md"):
        fm = read_fm(p)
        sp = (fm.get("source_path") or "").strip("\"'")
        if sp:
            got.add(sp.lower())
    return got


def card_name(src: Path, used: dict) -> str:
    parent = src.parent.name if src.parent.name not in ("", str(src.anchor)) else ""
    base = f"{parent} - {src.stem}" if parent else src.stem
    base = safe_name(base, 60)
    if base in used:
        used[base] += 1
        return f"{base} ({used[base]})"
    used[base] = 1
    return base


def build_card(src: Path, title: str, topic: str, seq: int, total: int) -> str:
    st = src.stat()
    mtime = datetime.fromtimestamp(st.st_mtime)
    size = human(st.st_size)
    kind = kind_label(src.suffix.lower())
    today = datetime.now().strftime("%Y-%m-%d")
    rel = str(src).replace("Q:\\", "").replace("\\", " / ")
    # WorkBuddy 配置备份快照：已不是知识内容，标 archived 便于筛除
    is_snapshot = "01_WorkBuddy核心" in str(src)
    status = "archived" if is_snapshot else "draft"
    extra_tag = "\n  - 备份快照" if is_snapshot else ""
    return f"""---
title: "{title.replace('"', '')}"
type: source
topic: "{topic}"
created: {today}
updated: {today}
tags:
  - 批量入库
  - 待补摘要{extra_tag}
project: 
source_path: '{src}'
source_size: {size}
source_mtime: {mtime:%Y-%m-%d}
notion_id: 
notion_url: 
status: {status}
---

# {title}

## 这是什么

_待补：一句话说明这份 {kind} 讲什么、什么来路。_

## 元数据

| 项 | 值 |
|---|---|
| 类型 | {kind} |
| 大小 | {size} |
| 修改时间 | {mtime:%Y-%m-%d %H:%M} |
| 来源目录 | `{rel}` |

## 核心内容摘要

_待补。_

## 相关

- [[{topic}]]
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    if not CARD_DIR.exists():
        CARD_DIR.mkdir(parents=True, exist_ok=True)

    files = collect()
    if args.limit:
        files = files[: args.limit]
    have = existing_sources()
    todo = [f for f in files if str(f).lower() not in have]

    print(f"扫描到文档 {len(files)} 份")
    print(f"已在库 {len(files) - len(todo)} 份，待入库 {len(todo)} 份")

    by_topic = {}
    for f in todo:
        by_topic[topic_for(f)] = by_topic.get(topic_for(f), 0) + 1
    print("按主题分布：")
    for k in sorted(by_topic):
        print(f"  {k:<14} {by_topic[k]:>5}")

    if args.dry_run:
        print("\n[dry-run] 未写入任何文件")
        return

    used, made, failed = {}, 0, []
    for i, src in enumerate(todo, 1):
        try:
            title = safe_name(f"{src.parent.name} - {src.stem}", 60) if src.parent.name else src.stem
            name = card_name(src, used)
            path = CARD_DIR / f"{name}.md"
            path.write_text(build_card(src, title, topic_for(src), i, len(todo)), encoding="utf-8")
            made += 1
        except Exception as e:
            failed.append(f"{src} :: {e}")
        if i % 200 == 0:
            print(f"  ...已处理 {i}/{len(todo)}")

    print(f"\n[完成] 生成卡片 {made} 张，失败 {len(failed)} 份")
    for f in failed[:10]:
        print(f"  失败：{f}")


if __name__ == "__main__":
    main()
