# obsidian-kb-cli

把散落在硬盘各处的资料、对话记录和产出物，逐步收进一个结构稳定的 Obsidian 知识库，并生成可推送到 Notion 的清单。

一套六件的命令行工具链，只用 Python 标准库（解析 Office/PDF 文件时按需装四个轻量包），没有任何框架依赖。

## 它解决什么问题

资料一多，典型困境是：文件散在十几个目录，扫描一遍要几小时；建了索引又会随文件挪动失效；想按主题看，靠文件夹又分不出层。

这套工具的做法是：**原始文件不动，只在库里放指针**。每条资料一张卡片，卡片记 `source_path`，正文放机器提取的摘录。主题靠固定编号对齐，层级靠 MOC 中间层实现（Obsidian 图谱只认 `[[链接]]`，不认文件夹）。

## 六个脚本

| 脚本 | 作用 |
|---|---|
| `kb.py` | 主入口：建对话沉淀 / 建资料卡片 / 登记产出物 / 回写 Notion / 重建索引 / 统计 / 输出待镜像清单 |
| `kb_import.py` | 批量扫描资料目录入库，幂等（已存在则跳过），按路径规则自动归主题 |
| `kb_digest.py` | 解析 PDF / Word / Excel / PowerPoint，把正文摘录填进对应卡片，标注「机器提取」 |
| `kb_notes.py` | 把现成的 Markdown 笔记原样迁入，补 frontmatter，不建卡片 |
| `kb_export.py` | 按主题导出条目清单，供推送到 Notion 时逐条对照 |
| `kb_moc.py` | 生成多级 MOC（Map of Content），让 Obsidian 图谱分层而不是糊成一团 |

## 快速开始

```bash
git clone https://github.com/qicongwei/obsidian-kb-cli.git
cd obsidian-kb-cli

# 用仓库自带的示例库试跑（含 1 条对话、1 张卡片、9 个主题主页）
python kb.py open      # 打印当前库路径
python kb.py stats     # 看条目统计
python kb.py index     # 重建九个主题的索引页
```

接自己的库只要设一个环境变量：

```bash
set KB_VAULT=D:\我的知识库          # Windows
export KB_VAULT=~/notes            # Linux / macOS
```

库目录按下面的结构建即可（`vault/` 就是示例库，可直接复制改名）：

```
vault/
├── 00_收集箱/          未分类的临时条目
├── 10_主题/            九个固定主题，每个目录一个同名主页（type: moc）
├── 20_资料卡片/        一条资料一张卡，正文放机器提取的摘录
├── 30_产出物/          自己生成的文件登记
├── 80_模板/            frontmatter 模板：对话沉淀 / 资料卡片 / 产出物登记
└── 90_系统/            索引与同步日志（脚本生成）
```

## 常用命令

```bash
# 建一条对话沉淀（默认进 07_对话精华，按年月分子目录）
python kb.py conv --title "为什么把缓存统一到 D 盘"

# 从文件建资料卡片（只存指针，不复制原文件）
python kb.py card --path "D:\资料\某论文.pdf" --topic 03_科研项目

# 登记自己生成的产出物
python kb.py output --title "某分析报告" --path "D:\报告.html" --topic 03_科研项目

# 扫描目录批量入库（先 --dry-run 看会建哪些）
set KB_SCAN_ROOTS=D:\资料;E:\课程
python kb_import.py --dry-run
python kb_import.py

# 给卡片填正文摘录（只读前几页，够用于检索）
python kb_digest.py --topics 03_科研项目 --limit 20

# 重建 MOC 层级
python kb_moc.py --topic 07_对话精华

# 导出待推 Notion 的清单
python kb_export.py
python kb.py pending
```

## 设计取舍

1. **九个主题编号固定**（`01_个人档案` … `09_资产索引`），Obsidian 与 Notion 两边靠它对齐。编号一旦改动，所有历史卡片的 `topic` 都要跟着改，所以不轻易动。
2. **原始文件只存指针**。卡片记 `source_path` 绝对路径，不复制文件本体——库的体积因此可控，代价是原文件挪位置后指针会失效。
3. **按路径规则归主题**，不是猜内容。`kb_import.py` 里的 `TOPIC_RULES` 是一组正则，命中哪条归哪个主题，规则明确、结果可复现。
4. **不编造内容**。`kb_digest.py` 只写真正提取到的文字并标注「机器提取」；旧格式（`.doc`/`.ppt`/`.xls`）和加密文件解析不了，如实标注，不填充占位符。
5. **MOC 里用文件名而非 title 建链**。54 组卡片标题重名时，用 `title` 建链会指向错的那条。

## 依赖

- Python 3.9+（主流程只用标准库）
- 解析文档时按需安装：

```bash
pip install pypdf python-docx openpyxl python-pptx
```

## 已知限制

1. `kb_import.py` 的主题归类规则是按个人目录习惯写的，接自己的资料库需要改 `TOPIC_RULES`。
2. `kb_digest.py` 对扫描版 PDF（图片型）提取不出文字，只能标注「无法解析」。
3. `kb_export.py` 只生成清单，真正推 Notion 需要外部 MCP 或 Notion API，不在本仓库范围内。
4. 索引页是覆盖写，手改会被下次 `kb.py index` 冲掉。

## 许可证

[MIT](LICENSE)
