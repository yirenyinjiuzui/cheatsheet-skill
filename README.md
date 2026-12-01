# 双语考试小抄 Skill

根据课件、复习报告和考试要求，生成可以照着解题的英文／中文 cheatsheet。
技能名：`bilingual-exam-cheatsheet`。

## 默认标准

- 严格两页 A4 横版，每页四栏，用于一张纸双面打印。
- 四周至少 5 mm 安全边距，检查最终 PDF 的实际内容边界。
- 英文约 6.5 pt，紧接中文约 5.5 pt；公式只保留一次。
- 黑色文字，浅灰背景和细边框区分重点，适合黑白打印。
- 不设总标题、页眉、页脚、页码和来源说明；保留有用的小节标题。
- 推导保留「已知 → 建模 → 求导 → 方程／矩阵 → 求解 → 核查」。
- 解释符号、矩阵行列与关键中间步骤，而不只是堆最终公式。
- 用户本次明确提出的页面、语言或字体要求覆盖默认值。

## 安装

对支持 Codex skill 安装的助手说：

> 从 https://github.com/yirenyinjiuzui/cheatsheet-skill 安装
> `bilingual-exam-cheatsheet`，技能目录为仓库中的同名子目录。

也可以克隆仓库，把整个 `bilingual-exam-cheatsheet/` 目录放进
`$CODEX_HOME/skills/`，未设置 `CODEX_HOME` 时使用 `~/.codex/skills/`。
在需要重新发现技能的客户端中，开启新对话后调用。

## 调用示例

```text
使用 $bilingual-exam-cheatsheet，根据附件课件和复习报告生成考试小抄。
课程：【课程名称】
考试范围：【开始章节】至【结束章节】，不包含【排除内容】。
题型：【大题／计算／证明／简答等】。
重点：【老师强调的内容】。
其余沿用 skill 的默认打印和双语标准。
```

修改已有文件时：

```text
使用 $bilingual-exam-cheatsheet，只把附件小抄的四周安全边距改成 5 mm。
其余内容和四栏布局保持原样，必要时微调间距或字号，并验证最终 PDF。
```

skill 不要求重复填写配置表，也不把某门课程的考试终点当作所有课程的范围。
未明确范围等关键条件时，助手会结合已有材料确认。

## 文件

```text
bilingual-exam-cheatsheet/
  SKILL.md                 使用流程与个人默认标准
  agents/openai.yaml       名称、简介和默认调用语句
  assets/cheatsheet.tex    XeLaTeX 四栏双语黑白模板
  scripts/check_pdf.py     PDF 尺寸、边界、字体和黑白渲染检查
```

模板是排版骨架，需要助手填入两页实际课程内容。它不包含课程 PDF、
个人课程笔记、商用字体文件或登录凭据。

## 编译和检查

需要 XeLaTeX、已安装的中文字体，以及 Poppler 的 `pdftoppm`。
模板会查找 Noto Sans CJK SC、Microsoft YaHei、Source Han Sans SC 或 PingFang SC。
也可以修改源文件选择其他已安装、可嵌入 PDF 的中文字体。

Python 检查依赖：

```shell
python -m pip install pdfplumber pypdf Pillow
```

在有 `build/` 目录的工作目录中编译，并检查最终交付文件：

```shell
xelatex -interaction=nonstopmode -halt-on-error -output-directory=build cheatsheet.tex
python path/to/bilingual-exam-cheatsheet/scripts/check_pdf.py build/cheatsheet.pdf --output-dir build/verification
```

检查器输出 `report.json` 和逐页 PNG，成功返回 0，失败或无法完成必要检查返回 1。
实际使用其他页数、栏数或边距时，使用 `--help` 查看对应参数。

自动检查不能代替人工查看：助手仍需逐页检查乱码、缺字、公式重叠、
栏布局与可读性，并核对数学内容。物理打印没有实测时，应明确说明。
正常版本优先嵌入字体；只有遇到实际阅读器兼容问题才另做转曲版本，并说明搜索／复制限制。
