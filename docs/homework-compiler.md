# Homework Compiler

Homework Compiler 将作业题目与手写解答配对，转写为 LaTeX，编译并逐页检查 PDF。交付文件包括 `.tex` 源文件与 `.pdf` 文档。

[技能目录](../skills/homework-compiler/) · [安装说明](../README.md#安装) · [工作流程](../skills/homework-compiler/SKILL.md)

## 功能

- 读取 PDF 格式的题目，以及 PDF 或图片格式的手写解答。
- 按题号、内容、页序和数学语境匹配题目与答案。
- 将题目与解答重新连续编号为 `Problem 1`、`Problem 2` 等。
- 清理 LaTeX 公式、符号、长公式换行与正文表达。
- 保留有意义的图、表和示意图，必要时嵌入原图。
- 提供英文与中文两套 LaTeX 模板。
- 使用 XeLaTeX 真实编译，并输出编译日志。
- 检查缺题、缺答、重复编号、歧义字迹和 PDF 排版问题。
- 在文末生成 AI 使用声明，说明模型仅参与整理、排版和语言优化。

## 工作边界

- 不生成原稿中不存在的核心解题思路或答案。
- 保留原稿中的数学结论，遇到疑似错误时不擅自改动。
- 遇到会改变数学含义的模糊字迹时，会指出来源页并请用户确认。
- 未解答的题目不会被自动补全。如需保留，会如实标注。
- 默认使用英文模板。只有用户明确要求时才使用中文模板。

## 依赖

### 必需依赖

- 支持 Skills 的 Codex 环境（桌面端、CLI 或 IDE 扩展）。
- Bash。
- `xelatex` 用于编译最终文档。

### 推荐依赖

- `latexmk` 可自动处理多轮 LaTeX 编译。未安装时脚本会连续运行两次 `xelatex`。
- Poppler 提供 `pdftoppm` 等命令，方便将输入和输出 PDF 渲染成图片并逐页检查。

macOS 可以通过 Homebrew 安装常用依赖。

```bash
brew install --cask mactex-no-gui
brew install poppler
```

安装 TeX 后如命令暂时不可见，请重新打开终端，再运行以下命令检查安装结果。

```bash
xelatex --version
latexmk --version
pdftoppm -v
```

中文模板默认使用 macOS 自带的 `Songti SC` 字体。在 Linux 或 Windows 上使用中文模板时，请将 [中文模板](../skills/homework-compiler/assets/template-zh.tex) 中的字体名改为系统已安装的 CJK 字体。

## 安装

按[仓库安装说明](../README.md#安装)安装 `skills/homework-compiler/`。安装后使用 `$homework-compiler` 调用。

## 使用方法

### 通过 Codex 使用

1. 作业题目，通常为一个 PDF。
2. 手写解答，可以是一个 PDF 或多张图片。
3. 作业标题和作者信息。Codex 会在生成文档前请你确认这两项。

在 Codex 中使用 `$homework-compiler` 显式调用。以下示例采用默认的英文模板。

```text
使用 $homework-compiler，把 questions.pdf 和 solutions.pdf 整理成英文作业 PDF。
标题为 Mathematical Statistics Assignment 2，作者为 Zhang San 20260001。
```

需要中文文档时，在指令里明确指定。

```text
使用 $homework-compiler，把题目.pdf 和手写解答.pdf 整理成中文作业 PDF。
标题为“概率论 作业 3”，作者为“张三 20260001”。
```

### 处理流程

1. 检查 XeLaTeX 等本地依赖。
2. 渲染并检查所有输入页面。
3. 建立题目与手写答案的对应关系，并报告缺失或歧义内容。
4. 请用户确认标题和作者信息。
5. 基于模板生成 LaTeX，统一排版和符号。
6. 编译 PDF，检查日志并逐页进行视觉校验。
7. 交付 `.tex`、`.pdf`，并说明仍未解决的原稿歧义。

### 手动编译 LaTeX

从仓库根目录运行[编译脚本](../skills/homework-compiler/scripts/compile_homework.sh)，传入 `.tex` 文件路径，还可以指定 PDF 的输出路径。

```bash
bash skills/homework-compiler/scripts/compile_homework.sh INPUT.tex [OUTPUT.pdf]
```

假设源文件保存在 `output/pdf/homework.tex`，可运行以下命令。

```bash
bash skills/homework-compiler/scripts/compile_homework.sh \
  output/pdf/homework.tex \
  output/pdf/homework.pdf
```

如果省略输出路径，PDF 会写入输入文件所在目录，并沿用输入文件名。脚本将 `.log` 写入 PDF 所在目录，编译结束后自动清理临时文件。

## 模板说明

默认使用[英文模板](../skills/homework-compiler/assets/template-en.tex)。如需[中文模板](../skills/homework-compiler/assets/template-zh.tex)，请在调用时明确指定。

生成文档前需要替换模板中的以下字段。

| 标记 | 内容 |
| --- | --- |
| `HOMEWORK-TITLE` | 作业标题 |
| `HOMEWORK-AUTHOR` | 姓名与学号 |
| `HOMEWORK-BODY` | 题目和解答正文 |
| `MODEL-NAME` | 实际使用的模型名称 |

两套模板中的 `\skillurl` 都指向 [Homework Compiler 技能目录](https://github.com/maozy-leo/codex-skills/tree/main/skills/homework-compiler)，无需手动填写。

正文中，每个 `problem` 环境应紧跟对应的 `solution` 环境。只有原稿或用户明确提供了注记时，才使用 `note` 环境。

## 技能结构

```text
skills/homework-compiler/
├── SKILL.md                    # 工作流程与约束
├── agents/
│   └── openai.yaml             # Codex 显示名称、简介和默认提示词
├── assets/
│   ├── template-en.tex         # 英文 LaTeX 模板
│   └── template-zh.tex         # 中文 LaTeX 模板
└── scripts/
    └── compile_homework.sh     # XeLaTeX 编译脚本
```

仓库根目录的 `tmp/` 和 `output/` 可用于存放渲染后的页面、中间产物及最终输出。Git 会忽略这两个目录。

## 常见问题

### 提示 `xelatex is required but was not found on PATH`

说明尚未安装 TeX 发行版，或 TeX 的可执行目录未加入 `PATH`。安装 MacTeX、TeX Live 或 MiKTeX 后重新打开终端，再运行 `xelatex --version` 检查。

### 中文编译时提示字体不存在

将 `template-zh.tex` 中的 `Songti SC` 替换为当前系统已有的中文字体，并保证 XeLaTeX 可以识别该字体。

### Skill 没有出现在 Codex 中

检查安装目录下能否直接找到 `homework-compiler/SKILL.md`，并确认文件顶部包含有效的 `name` 与 `description`。更新后重启 Codex。

### PDF 编译成功但排版异常

检查生成的 `.log` 是否包含缺失字体、缺失引用或影响可读性的 overfull box。随后将 PDF 渲染为图片逐页检查，修正后重新编译。
