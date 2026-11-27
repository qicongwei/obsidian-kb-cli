#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb_export.py —— 按主题导出资料清单（供推送到 Notion）

输出：_kb_lists/<主题>.md，每个文件是一条可直接放进 Notion 的 Markdown 正文。
"""

import sys
from collections import defaultdict
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))
from kb import VAULT, TOPICS, read_fm, iter_notes

OUT = Path(__file__).parent / "_kb_lists"


def src_group(sp: str) -> str:
    """把源路径归并成可读的来源标签"""
    p = sp.replace("/", "\\")
    for key, label in (
        ("20_科研实验\\02_Exp1000", "Exp1000 研究编码"),
        ("20_科研实验\\01_脑电心电实验", "脑电心电实验"),
        ("20_科研实验\\03_论文文献", "论文文献"),
        ("20_科研实验\\04_课题材料", "课题材料"),
        ("20_科研实验\\05_产品内容", "脑电设备手册"),
        ("40_个人成长\\CDA", "CDA 备考"),
        ("40_个人成长\\个人简历", "个人简历"),
        ("40_个人成长\\Extracurricular", "课外活动"),
        ("40_个人成长\\26英格科技培训", "英格科技培训"),
        ("40_个人成长\\Miscellaneous", "其他资料"),
        ("30_Projects\\Competitions", "竞赛"),
        ("30_Projects\\Java课程设计", "Java 课程设计"),
        ("30_Projects\\个人项目集", "个人项目集"),
        ("10_学习课程", "课程资料"),
        ("00_Inbox\\系统重装备份", "系统重装备份"),
    ):
        if key in p:
            return label
    return "其他"


def main():
    OUT.mkdir(exist_ok=True)
    buckets = defaultdict(list)
    for p in iter_notes():
        fm = read_fm(p)
        if fm.get("type") != "source":
            continue
        topic = (fm.get("topic") or "").strip("\"'")
        if topic not in TOPICS:
            continue
        buckets[topic].append({
            "title": fm.get("title") or p.stem,
            "size": fm.get("source_size", ""),
            "mtime": fm.get("source_mtime", ""),
            "path": (fm.get("source_path") or "").strip("\"'"),
            "status": fm.get("status", ""),
        })

    for topic in TOPICS:
        items = buckets.get(topic, [])
        groups = defaultdict(list)
        for it in items:
            groups[src_group(it["path"])].append(it)

        lines = [
            f"本主题共收录 **{len(items)}** 份资料，按来源分组。"
            "所有条目为索引卡，原始文件保持原位不动。",
            "",
        ]
        for g in sorted(groups, key=lambda k: -len(groups[k])):
            gs = groups[g]
            lines.append(f"## {g}（{len(gs)} 份）")
            lines.append("")
            for it in sorted(gs, key=lambda x: x["title"]):
                meta = " · ".join(x for x in (it["size"], it["mtime"]) if x)
                lines.append(f"- {it['title']}" + (f" — {meta}" if meta else ""))
            lines.append("")

        (OUT / f"{topic}.md").write_text("\n".join(lines), encoding="utf-8")
        print(f"[EXPORT] {topic}: {len(items)} 份 → {len(groups)} 个来源组")

    print(f"\n输出目录：{OUT}")


if __name__ == "__main__":
    main()
