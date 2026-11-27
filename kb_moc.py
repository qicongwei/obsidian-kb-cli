#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb_moc.py —— 给主题建立多级 MOC（Map of Content）层，让关系图谱出现多级枝干

原理：Obsidian 图谱只认链接，不认文件夹。要让图谱分层，必须插入中间层笔记，
      并让卡片链向它、它再链向上级。

层级：知识库首页 → 九大主题 → 子主题 → 子子主题 → 卡片

用法：
    python kb_moc.py --topic 03_科研项目 --dry-run
    python kb_moc.py --topic 03_科研项目
"""

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))
from kb import VAULT, read_fm, set_fm_field, yaml_val

# 每个主题的子主题定义：(MOC 名, 匹配源路径的判定函数)
# 判定函数吃 source_path，返回 True 表示归入该子主题
TOPIC_TREES = {
    "01_个人档案": [
        ("学籍与成绩", lambda s: "成绩" in s or "转专业" in s or "选课" in s or "G2" in s or "G3" in s),
        ("个人写作", lambda s: "在AI浪潮中重构" in s or "实践论" in s or "专业导论" in s),
        ("证件与财务", lambda s: "银行" in s or "微信支付" in s or "学籍在线验证" in s or "3240803042" in s),
    ],
    "02_职业发展": [
        ("英语备考", lambda s: any(k in s for k in ("四级", "六级", "4级", "王菲", "口语", "新视野", "新文道", "高频词汇", "背诵"))),
        ("课外与学生工作", lambda s: any(k in s for k in ("Extracurricular", "三下乡", "社会实践", "简历大赛", "手绘乡村", "红丝带", "科技部", "母校行", "社团", "志愿", "中青网", "调研报告", "新闻稿"))),
        ("学科竞赛", lambda s: "Competitions" in s),
        ("CDA 备考", lambda s: "CDA商业数据分析" in s),
        ("简历与求职", lambda s: "个人简历" in s),
    ],
    "03_科研项目": [
        ("Exp1000 研究编码", lambda s: "02_Exp1000研究项目" in s),
        ("睿脑明心项目", lambda s: "睿脑明心" in s or "EEQG" in s),
        ("脑电心电实验", lambda s: "01_脑电心电实验" in s or "ERP 论文" in s),
        ("锂离子电池课题", lambda s: "03_论文文献" in s or "任务书" in s),
        ("其他课题", lambda s: any(k in s for k in ("ReAct", "大五人格", "GS-F-0064"))),
        ("论文写作材料", lambda s: "04_课题材料" in s),
        ("脑电设备手册", lambda s: "05_产品内容" in s),
    ],
    "04_开发项目": [
        ("在线药品收费系统", lambda s: "MedicineSystem" in s or "在线药品收费系统" in s),
        ("短视频用户分析", lambda s: "短视频APP" in s),
        ("MATLAB 机器学习", lambda s: "MATLAB机器学习入门" in s),
        ("R 语言分析", lambda s: "R_analysis" in s or "R语言UCI" in s or "\\output\\" in s),
    ],
    "05_学习笔记": [
        ("软件工具", lambda s: any(k in s for k in ("(Pr)", "(PR)", "PR快", "PS初级", "WPP", "WPS ("))),
        ("其他学习资料", lambda s: any(k in s for k in ("高等数学", "背诵完精彩文章", "1774526", "1774529", "1776925", "1776931", "在帮我生成几个", "蓝心小V", "5356f075", "2026011815114857", "5.docx", "select ascii", "课程报告样例", "选择题", "霜凝西风", "管理学原理"))),
        ("2023-2024 第二学期", lambda s: "2023-2024_Semester2" in s or "数据汇总" in s or "统计数据对比" in s or "数据2020" in s),
        ("2024-2025 第一学期", lambda s: "2024-2025_Semester1" in s),
        ("2024-2025 第二学期", lambda s: "2024-2025_Semester2" in s),
        ("2025-2026 第一学期", lambda s: "2025-2026_Semester1" in s or "Activity与Intent" in s or "UI设计应用" in s),
        ("课程项目", lambda s: "Course_Projects" in s),
        ("选修课程", lambda s: "Elective_Courses" in s),
        ("证书与考试", lambda s: "Certificates_Exams" in s),
        ("数学建模与工具", lambda s: "Miscellaneous" in s),
        ("英格科技培训", lambda s: "26英格科技培训" in s),
    ],
    "06_环境档案": [
        ("本机档案", lambda s: "00_本机档案" in s or "电脑环境全量盘点" in s),
        ("WorkBuddy 配置快照", lambda s: "01_WorkBuddy核心" in s),
        ("重装与恢复清单", lambda s: "系统重装备份" in s),
    ],
}

# 子主题之下再分一层：(子主题名, MOC 名, 判定函数)
SUB_TREES = {
    "Exp1000 研究编码": [
        ("基础与模板", lambda s: "基础文件" in s),
        ("初始编码表", lambda s: "初始文件" in s),
        ("第一批", lambda s: "\\第一批\\" in s),
        ("第二批", lambda s: "\\第二批\\" in s),
        ("第三批", lambda s: "\\第三批\\" in s),
        ("第四批", lambda s: "\\第四批\\" in s),
        ("返工与校验", lambda s: "返工单" in s or "返工文件" in s),
        ("大模型结果", lambda s: "大模型结果" in s),
        ("中文语料", lambda s: "\\中文\\" in s),
    ],
    "脑电心电实验": [
        ("文献库", lambda s: "\\文献\\" in s),
        ("实验培训", lambda s: "文档总结" in s),
        ("脑象图研究", lambda s: "胡桂兰" in s),
        ("脑电论文", lambda s: "脑电论文" in s),
    ],
    "课外与学生工作": [
        ("科技部", lambda s: "科技部" in s or "A——科技部" in s),
        ("科技节与车模大赛", lambda s: "车模" in s or "科技节" in s),
        ("团员与团课", lambda s: "团员" in s),
        ("社会实践", lambda s: "母校行" in s or "菌业先锋" in s),
        ("简历大赛", lambda s: "个人简历大赛" in s),
    ],
    "学科竞赛": [
        ("市调大赛", lambda s: "市调比赛" in s or "正大杯" in s),
        ("工行杯", lambda s: "工行杯" in s),
        ("星光杯与挑战杯", lambda s: any(k in s for k in ("星光杯", "挑战杯", "竞赛申报书", "竞赛章程", "作品承诺书", "赛事组织", "评审规则", "作品信息汇总"))),
    ],
    "2024-2025 第一学期": [
        ("数据库 DBS", lambda s: "DBS数据库" in s),
        ("大数据分布式计算", lambda s: "大数据分布式" in s),
        ("数据结构", lambda s: "数据结构" in s),
        ("前端开发", lambda s: "前端开发" in s),
        ("信息组织与检索", lambda s: "信息组织" in s),
        ("Python 数据分析", lambda s: "数据分析python" in s),
    ],
"2024-2025 第二学期": [
        ("数据挖掘原理与技术", lambda s: "数据挖掘原理与技术" in s),
        ("管理系统模拟", lambda s: "管理系统模拟" in s),
        ("Java 程序设计", lambda s: "a-java程序设计" in s),
        ("计算机网络与应用", lambda s: "a-计算机网络与应用" in s),
        ("思政与职业发展", lambda s: "职业生涯发展" in s or "马克思主义" in s or "习近平" in s),
        ("R 语言", lambda s: "R_langguage" in s or "R语言" in s),
        ("管理信息系统", lambda s: any(k in s for k in ("管理信息系统", "系统调试", "系统运行管理", "系统评价", "业务流程分析", "决策树和判定表", "ERP助力", "案例研究要求"))),
    ],
    "数学建模与工具": [
        ("优化算法", lambda s: any(k in s for k in ("遗传算法", "蚁群算法", "粒子群", "模拟退火", "免疫", "蝙蝠算法", "GA三维"))),
        ("机器学习与分类", lambda s: any(k in s for k in ("神经网络", "支持向量机", "SVM", "K均值", "SOM", "决策树", "Logistic", "密度聚类", "贝叶斯", "分类问题"))),
        ("综合评价方法", lambda s: any(k in s for k in ("层次分析法", "Topsis", "TOPSIS", "模糊综合", "熵值法", "灰色关联", "秩和比", "DEA", "DWRR", "主成分分析"))),
        ("预测与时间序列", lambda s: any(k in s for k in ("灰色预测", "时间序列", "三次指数平滑", "马尔科夫"))),
        ("微分方程与仿真", lambda s: any(k in s for k in ("元胞自动机", "常微分", "偏微分", "种群竞争", "FEATool"))),
        ("统计与回归", lambda s: any(k in s for k in ("SPSS", "非线性回归", "回归问题"))),
        ("路径与图论", lambda s: any(k in s for k in ("TSP", "图论", "选址问题"))),
        ("其他方法与工具", lambda s: any(k in s for k in ("小波", "云模型", "蒙特卡罗", "插值", "规划模型"))),
    ],
    "英格科技培训": [
        ("课程课件", lambda s: "26英格科技培训\\" in s and "视频总结" not in s),
        ("信息管理前段", lambda s: "信息管理第" in s),
        ("江大信管后段", lambda s: "江大信管" in s),
    ],
    "2023-2024 第二学期": [
        ("Excel 与 Tableau", lambda s: "tableau" in s.lower() or "Tableau材料" in s),
        ("课堂练习", lambda s: "课堂练习" in s),
        ("数据分析赛题", lambda s: "赛题" in s or "数据分析题目" in s),
    ],
    "选修课程": [
        ("MATLAB 机器学习课件", lambda s: "基于matlab的机器学习入门" in s),
        ("数据集与练习", lambda s: "鸢尾花" in s or "波士顿房价" in s),
        ("其他选修", lambda s: "上古文化" in s or "植物鉴赏" in s),
    ],
    "WorkBuddy 配置快照": [
        ("身份文件", lambda s: any(k in s for k in ("IDENTITY", "MEMORY", "SOUL", "USER"))),
        ("技能文档", lambda s: "SKILL" in s or "README" in s),
        ("参考文档", lambda s: "references" in s.lower() or "README" in s),
        ("模板与配置", lambda s: "TEMPLATES" in s or "memory" in s.lower()),
    ],
    "锂离子电池课题": [
        ("英文文献", lambda s: "03_论文文献" in s),
        ("任务书", lambda s: "任务书" in s),
    ],
    "MATLAB 机器学习": [
        ("数据集", lambda s: " datasets" in s or "数据集" in s),
        ("课程课件", lambda s: "MATLAB机器学习入门" in s),
    ],
    "课程项目": [
        ("数据挖掘作品", lambda s: "数据挖掘课作品" in s),
        ("其他项目", lambda s: "课程项目" in s),
    ],
}

MOC_TEMPLATE = """---
title: {title}
type: moc
topic: "{topic}"
parent: "{parent}"
created: {today}
updated: {today}
tags:
  - MOC
  - {tagon}
status: active
---

# {title}

{desc}

- 上级：[[{parent}]]
{children_line}

## 下辖资料（{count} 份）

<!-- INDEX_START -->
{items}
<!-- INDEX_END -->

## 说明

本页由 `kb_moc.py` 维护条目列表。图谱里这一层就是多级分类的中间节点。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的 MOC 页")
    args = ap.parse_args()

    topic = args.topic
    if topic not in TOPIC_TREES:
        print(f"[错误] 尚未定义 {topic} 的层级规则。已定义：{', '.join(TOPIC_TREES)}")
        sys.exit(1)

    today = datetime.now().strftime("%Y-%m-%d")
    tdir = VAULT / "10_主题" / topic

    # 收集该主题所有卡片
    cards = []
    for p in (VAULT / "20_资料卡片").rglob("*.md"):
        fm = read_fm(p)
        if fm.get("type") != "source":
            continue
        if (fm.get("topic") or "").strip("\"'") != topic:
            continue
        sp = (fm.get("source_path") or "").strip("\"'")
        cards.append({"path": p, "title": fm.get("title") or p.stem, "sp": sp, "fm": fm})

    print(f"{topic}：{len(cards)} 张卡片")

    # 分配：每张卡找到最深的归属（先子子层，再子层，最后主题）
    assign = {}   # card_path -> (l2_name or None, l3_name or None)
    l2_buckets, l3_buckets = {}, {}

    for c in cards:
        l2 = l3 = None
        for name, fn in TOPIC_TREES[topic]:
            try:
                if fn(c["sp"]):
                    l2 = name
                    break
            except Exception:
                pass
        if l2 and l2 in SUB_TREES:
            for name, fn in SUB_TREES[l2]:
                try:
                    if fn(c["sp"]):
                        l3 = name
                        break
                except Exception:
                    pass
        assign[c["path"]] = (l2, l3)
        if l2:
            l2_buckets.setdefault(l2, []).append(c)
            if l3:
                l3_buckets.setdefault((l2, l3), []).append(c)

    print("\n子主题分配：")
    for name, _ in TOPIC_TREES[topic]:
        n = len(l2_buckets.get(name, []))
        subs = [(k[1], len(v)) for k, v in l3_buckets.items() if k[0] == name]
        print(f"  {name}: {n} 份" + (f"  → 再分 {len(subs)} 层" if subs else ""))
        for sn, sv in subs:
            print(f"      └ {sn}: {sv}")

    unassigned = [c for c in cards if not assign[c["path"]][0]]
    if unassigned:
        print(f"  未归入子主题: {len(unassigned)} 份")
        for c in unassigned[:5]:
            print(f"      {c['title'][:50]}")

    if args.dry_run:
        print("\n[dry-run] 未写入")
        return

    created = []
    # 1. 建子主题 MOC
    for l2name, _ in TOPIC_TREES[topic]:
        items = l2_buckets.get(l2name, [])
        subs = [(sn, sv) for (k2, sn), sv in l3_buckets.items() if k2 == l2name]
        children_line = ""
        if subs:
            children_line = "- 下辖子主题：" + "、".join(f"[[{sn}]]" for sn, _ in subs)

        fname = f"{l2name}.md"
        fpath = tdir / fname
        if fpath.exists() and not args.force:
            continue
        lines = []
        for sn, _ in subs:
            lines.append(f"- 📁 [[{sn}]]")
        for c in sorted(items, key=lambda x: x["title"]):
            if assign[c["path"]][1]:
                continue  # 已归入子子主题，不重复列
            lines.append(f"- 📄 [[{c['path'].stem}]]")
        body = MOC_TEMPLATE.format(
            title=l2name, topic=topic, parent=topic, today=today,
            tagon=f"科研/{l2name}", desc=f"本层共 {len(items)} 份资料。",
            children_line=children_line, count=len(items),
            items="\n".join(lines) or "_暂无条目_",
        )
        fpath.write_text(body, encoding="utf-8")
        created.append(fname)

    # 2. 建子子主题 MOC
    for (l2name, l3name), items in l3_buckets.items():
        fname = f"{l3name}.md"
        fpath = tdir / fname
        if fpath.exists() and not args.force:
            print(f"  [跳过] 同名已存在：{fname}")
            continue
        lines = [f"- 📄 [[{c['path'].stem}]]" for c in sorted(items, key=lambda x: x["path"].stem)]
        body = MOC_TEMPLATE.format(
            title=l3name, topic=topic, parent=l2name, today=today,
            tagon=f"科研/{l2name}/{l3name}", desc=f"本层共 {len(items)} 份资料。",
            children_line="", count=len(items),
            items="\n".join(lines) or "_暂无条目_",
        )
        fpath.write_text(body, encoding="utf-8")
        created.append(fname)

    # 3. 给卡片补链接与 moc 字段（幂等）
    touched = 0
    for c in cards:
        l2, l3 = assign[c["path"]]
        if not l2:
            continue
        add = [f"[[{l2}]]"] + ([f"[[{l3}]]"] if l3 else [])
        text = c["path"].read_text(encoding="utf-8")
        original = text
        # 记录归属，供 kb.py index 把卡片从主题页下移
        target = l3 or l2
        if (c["fm"].get("moc") or "").strip("\"'") != target:
            text = set_fm_field(text, "moc", yaml_val(target))
        missing = [a for a in add if a not in text]
        if missing:
            text = text.rstrip() + "\n" + "\n".join(f"- {m}" for m in missing) + "\n"
        if text != original:
            c["path"].write_text(text, encoding="utf-8")
            touched += 1

    print(f"\n[完成] 新建 MOC {len(created)} 个，更新卡片链接 {touched} 张")
    for n in created:
        print(f"  + {n}")


if __name__ == "__main__":
    main()
