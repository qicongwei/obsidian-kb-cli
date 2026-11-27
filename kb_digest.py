#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
kb_digest.py —— 为已有资料卡片填充正文摘录

不编造内容：直接解析源文件，把提取到的正文片段写进卡片，标注「机器提取」。
旧格式（.doc/.ppt/.xls）与加密文件无法解析，如实标注。

用法：
    python kb_digest.py --topics 02_职业发展 03_科研项目
    python kb_digest.py --topics 03_科研项目 --limit 10
"""

import argparse
import re
import sys
import traceback
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))
from kb import VAULT, read_fm

CARD_DIR = VAULT / "20_资料卡片"
PREVIEW = Path(__file__).parent / "_kb_lists" / "_摘要预览.md"

MAX_CHARS = 600          # 写进卡片的摘录长度
PDF_MAX_PAGES = 3        # PDF 只读前几页
XLSX_MAX_ROWS = 8


def clean(t: str) -> str:
    t = re.sub(r"[ \t\u3000]+", " ", t or "")
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def from_pdf(p: Path) -> str:
    from pypdf import PdfReader
    r = PdfReader(str(p))
    out = []
    for i, page in enumerate(r.pages[:PDF_MAX_PAGES]):
        try:
            out.append(page.extract_text() or "")
        except Exception:
            pass
        if sum(len(x) for x in out) > MAX_CHARS * 2:
            break
    txt = clean("\n".join(out))
    return "\n\n_（第 1–%d 页提取，共 %d 页）_" % (min(PDF_MAX_PAGES, len(r.pages)), len(r.pages)) if txt else ""


def from_docx(p: Path) -> str:
    import docx
    d = docx.Document(str(p))
    parts = [para.text for para in d.paragraphs if para.text.strip()]
    for tb in d.tables[:3]:
        for row in tb.rows[:5]:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return clean("\n".join(parts))


def from_xlsx(p: Path) -> str:
    import openpyxl
    wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
    lines = [f"工作表：{', '.join(wb.sheetnames[:8])}"]
    for ws in wb.worksheets[:2]:
        lines.append(f"\n[{ws.title}]")
        n = 0
        for row in ws.iter_rows(values_only=True):
            vals = [str(v).strip() for v in row if v is not None and str(v).strip()]
            if vals:
                lines.append(" | ".join(vals[:12]))
                n += 1
            if n >= XLSX_MAX_ROWS:
                break
    wb.close()
    return clean("\n".join(lines))


def from_csv(p: Path) -> str:
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with open(p, encoding=enc) as f:
                return clean("".join(f.readlines()[:XLSX_MAX_ROWS]))
        except Exception:
            continue
    return ""


def from_text(p: Path) -> str:
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            return clean(p.read_text(encoding=enc)[: MAX_CHARS * 2])
        except Exception:
            continue
    return ""


def from_pptx(p: Path) -> str:
    from pptx import Presentation
    prs = Presentation(str(p))
    parts = []
    for i, slide in enumerate(list(prs.slides)[:12], 1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    texts.append(t)
        if texts:
            parts.append(f"[第{i}页] " + " / ".join(texts))
    return clean("\n".join(parts))


EXTRACTORS = {
    ".pdf": from_pdf, ".docx": from_docx, ".xlsx": from_xlsx,
    ".csv": from_csv, ".md": from_text, ".pptx": from_pptx,
}


def extract(p: Path) -> tuple[str, str]:
    """返回 (摘录文本, 状态说明)"""
    ext = p.suffix.lower()
    fn = EXTRACTORS.get(ext)
    if not fn:
        return "", f"{ext or '未知'} 为旧格式或二进制，本机无解析器，需手动查看"
    if not p.exists():
        return "", "源文件已不存在"
    try:
        txt = fn(p)
        if not txt.strip():
            return "", "文件可读但未提取到文字（可能是扫描件或纯图片）"
        if len(txt) > MAX_CHARS:
            txt = txt[:MAX_CHARS].rstrip() + " …"
        return txt, ""
    except Exception as e:
        return "", f"解析失败：{type(e).__name__}"


def rebuild(text: str, excerpt: str, note: str, title: str, kind: str) -> str:
    if excerpt:
        what = f"这是《{title}》，{kind}。以下为文件正文的机器提取片段，未做人工提炼。"
        body = excerpt
    else:
        what = f"这是《{title}》，{kind}。{note}"
        body = "_未能提取正文。_"

    text = re.sub(
        r"(## 这是什么\n\n).*?(\n\n## 元数据)",
        lambda m: m.group(1) + what + m.group(2),
        text, count=1, flags=re.S,
    )
    text = re.sub(
        r"(## 核心内容摘要\n\n).*?(\n\n## 相关)",
        lambda m: m.group(1) + "### 内容摘录（机器提取）\n\n" + body + m.group(2),
        text, count=1, flags=re.S,
    )
    text = text.replace("  - 待补摘要", "  - 已提取正文")
    text = re.sub(r"^status: draft$", "status: active", text, count=1, flags=re.M)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", nargs="+", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pending-only", action="store_true", help="只处理仍是待补摘要的卡片")
    args = ap.parse_args()

    targets = []
    for p in CARD_DIR.rglob("*.md"):
        fm = read_fm(p)
        if fm.get("type") != "source":
            continue
        if (fm.get("topic") or "").strip("\"'") not in args.topics:
            continue
        sp = (fm.get("source_path") or "").strip("\"'")
        if not sp:
            continue
        if args.pending_only:
            tags = str(fm.get("tags") or "")
            if "待补摘要" not in tags:
                continue
        targets.append((p, Path(sp), fm))

    if args.limit:
        targets = targets[: args.limit]
    print(f"待处理 {len(targets)} 张卡片")

    ok = noex = fail = 0
    previews = []
    for i, (card, src, fm) in enumerate(targets, 1):
        title = fm.get("title") or card.stem
        kind = {"pdf": "PDF 文档", "docx": "Word 文档", "xlsx": "Excel 表格",
                "md": "Markdown 笔记", "csv": "CSV 数据表"}.get(src.suffix.lstrip(".").lower(), "文件")
        try:
            excerpt, note = extract(src)
            text = card.read_text(encoding="utf-8")
            card.write_text(rebuild(text, excerpt, note, title, kind), encoding="utf-8")
            if excerpt:
                ok += 1
                previews.append(f"## {title}\n\n{excerpt[:200]}\n")
            else:
                noex += 1
                previews.append(f"## {title}\n\n_无正文：{note}_\n")
        except Exception:
            fail += 1
        if i % 25 == 0:
            print(f"  ...{i}/{len(targets)}")

    PREVIEW.parent.mkdir(exist_ok=True)
    PREVIEW.write_text("\n".join(previews), encoding="utf-8")
    print(f"\n[完成] 有正文 {ok} · 无正文 {noex} · 失败 {fail}")
    print(f"抽查文件：{PREVIEW}")


if __name__ == "__main__":
    main()
