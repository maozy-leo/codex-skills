# Homework Compiler

Homework Compiler 是一个面向 Codex 的作业整理 Skill。它将作业题目与手写解答配对、转写并整理为规范的 LaTeX，经过真实编译和逐页检查后，输出可提交的 `.tex` 源文件与 `.pdf` 文档。

项目的目标是忠实呈现已有解答：它可以改善排版、符号一致性和语言表达，但不会替用户补写缺失答案，也不会擅自修改原解答的核心思路或数学结论。

## 功能

- 读取 PDF 格式的题目，以及 PDF 或图片格式的手写解答。
- 按题号、内容、页序和数学语境匹配题目与答案。
- 将题目与解答重新连续编号为 `Problem 1`、`Problem 2` 等。
- 清理 LaTeX 公式、符号、长公式换行与正文表达。
- 保留有意义的图、表和示意图；必要时嵌入原图。
- 提供英文与中文两套 LaTeX 模板。
- 使用 XeLaTeX 真实编译，并输出编译日志。
- 检查缺题、缺答、重复编号、歧义字迹和 PDF 排版问题。
- 在文末生成 AI 使用声明，说明模型仅参与整理、排版和语言优化。

## 工作边界

Homework Compiler 以手写解答为内容依据：

- 不生成原稿中不存在的核心解题思路或答案。
- 不静默修正疑似数学错误。
- 遇到会改变数学含义的模糊字迹时，会指出来源页并请用户确认。
- 未解答的题目不会被自动补全；如需保留，会如实标注。
- 默认使用英文模板；只有用户明确要求时才使用中文模板。

## 依赖

### 必需依赖

- 支持 Skills 的 Codex 环境（桌面端、CLI 或 IDE 扩展）。
- Bash。
- `xelatex`：用于编译最终文档。

### 推荐依赖

- `latexmk`：自动处理多轮 LaTeX 编译；未安装时脚本会连续运行两次 `xelatex`。
- Poppler（提供 `pdftoppm` 等命令）：用于将输入和输出 PDF 渲染成图片并逐页检查。

macOS 可以通过 Homebrew 安装常用依赖：

```bash
brew install --cask mactex-no-gui
brew install poppler
```

安装 TeX 后如命令暂时不可见，请重新打开终端，并确认：

```bash
xelatex --version
latexmk --version
pdftoppm -v
```

中文模板默认使用 macOS 自带的 `Songti SC` 字体。在 Linux 或 Windows 上使用中文模板时，请将 `assets/template-zh.tex` 中的字体名改为系统已安装的 CJK 字体。

## 从 GitHub 安装到 Codex

Codex 会从项目级 `.agents/skills` 目录或用户级 `~/.agents/skills` 目录发现本地 Skill。官方说明见 [Build skills](https://developers.openai.com/codex/skills)。

### 使用 Skill Installer（推荐）

在 Codex 中调用内置的 Skill Installer，并提供本仓库地址：

```text
$skill-installer 从 https://github.com/maozy-leo/Homework-Compiler 安装 homework-compiler
```

安装完成后即可通过 `$homework-compiler` 调用。如果 Skill 没有立即出现，请重启 Codex。

### 手动安装到所有项目

克隆仓库，并将 Skill 目录复制到用户级目录：

```bash
git clone https://github.com/maozy-leo/Homework-Compiler.git
mkdir -p ~/.agents/skills/homework-compiler
cp -R Homework-Compiler/homework-compiler/. ~/.agents/skills/homework-compiler/
```

后续更新时，在克隆的 `Homework-Compiler` 目录中执行 `git pull`，再重新复制 `homework-compiler` 目录。

### 手动安装到当前项目

在目标项目的根目录中执行：

```bash
git clone https://github.com/maozy-leo/Homework-Compiler.git
mkdir -p .agents/skills/homework-compiler
cp -R Homework-Compiler/homework-compiler/. .agents/skills/homework-compiler/
```

Codex 通常会自动发现新增或更新的 Skill。也可以使用符号链接进行本地开发，Codex 支持跟随 Skill 目录的符号链接。

## 使用方法

### 通过 Codex 使用

准备以下输入：

1. 作业题目，通常为一个 PDF。
2. 手写解答，可以是一个 PDF 或多张图片。
3. 作业标题和作者信息；若材料中无法可靠推断，Codex 会请你确认。

在 Codex 中使用 `$homework-compiler` 显式调用，例如：

```text
使用 $homework-compiler，把 questions.pdf 和 solutions.pdf 整理成英文作业 PDF。
标题为 Mathematical Statistics Assignment 2，作者为 Zhang San 20260001。
```

中文文档需要明确指定：

```text
使用 $homework-compiler，把题目.pdf 和手写解答.pdf 整理成中文作业 PDF。
标题为“概率论 作业 3”，作者为“张三 20260001”。
```

典型流程如下：

1. 检查 XeLaTeX 等本地依赖。
2. 渲染并检查所有输入页面。
3. 建立题目与手写答案的对应关系，并报告缺失或歧义内容。
4. 请用户确认标题和作者信息。
5. 基于模板生成 LaTeX，统一排版和符号。
6. 编译 PDF，检查日志并逐页进行视觉校验。
7. 交付 `.tex`、`.pdf`，并说明仍未解决的原稿歧义。

### 手动编译 LaTeX

编译脚本接受一个必需的 `.tex` 输入路径和一个可选的 PDF 输出路径：

```bash
bash homework-compiler/scripts/compile_homework.sh INPUT.tex [OUTPUT.pdf]
```

示例：

```bash
bash homework-compiler/scripts/compile_homework.sh \
  output/pdf/homework.tex \
  output/pdf/homework.pdf
```

如果省略输出路径，PDF 会写入输入文件所在目录，并沿用输入文件名。脚本还会在同一目录写入对应的 `.log` 文件；中间构建文件位于临时目录，并在结束后自动清理。

## 模板说明

- `homework-compiler/assets/template-en.tex`：英文模板，默认使用。
- `homework-compiler/assets/template-zh.tex`：中文模板，需用户明确指定。

生成文档前需要替换模板中的以下字段：

- `HOMEWORK-TITLE`：作业标题。
- `HOMEWORK-AUTHOR`：姓名与学号。
- `HOMEWORK-BODY`：题目和解答正文。
- `SKILL-URL`：已默认设置为本项目的 GitHub 地址，无需用户额外输入。
- `MODEL-NAME`：实际使用的模型名称。

AI 使用声明中的 `\skillurl` 已固定为
`https://github.com/maozy-leo/Homework-Compiler`，生成文档时无需用户提供 URL。

正文中，每个 `problem` 环境应紧跟对应的 `solution` 环境；只有原稿或用户明确提供了注记时，才使用 `note` 环境。

## 项目结构

```text
.
├── .gitignore
├── README.md
└── homework-compiler/
    ├── SKILL.md                    # Skill 的完整工作流程与约束
    ├── agents/
    │   └── openai.yaml             # Codex UI 名称、简介和默认提示词
    ├── assets/
    │   ├── template-en.tex         # 英文 LaTeX 模板
    │   └── template-zh.tex         # 中文 LaTeX 模板
    └── scripts/
        └── compile_homework.sh      # XeLaTeX 编译脚本
```

`tmp/` 和 `output/` 可用于存放渲染后的页面、中间产物及最终输出，它们不是 Skill 本体的一部分，也不会提交到 GitHub。

## 常见问题

### 提示 `xelatex is required but was not found on PATH`

说明尚未安装 TeX 发行版，或 TeX 的可执行目录未加入 `PATH`。安装 MacTeX、TeX Live 或 MiKTeX 后重新打开终端，再运行 `xelatex --version` 检查。

### 中文编译时提示字体不存在

将 `template-zh.tex` 中的 `Songti SC` 替换为当前系统已有的中文字体，并保证 XeLaTeX 可以识别该字体。

### Skill 没有出现在 Codex 中

确认目录结构为 `.agents/skills/homework-compiler/SKILL.md` 或 `~/.agents/skills/homework-compiler/SKILL.md`，并检查 `SKILL.md` 顶部是否保留有效的 `name` 与 `description`。仍未出现时，重启 Codex。

### PDF 编译成功但排版异常

检查生成的 `.log` 是否包含缺失字体、缺失引用或影响可读性的 overfull box；随后将 PDF 渲染为图片逐页检查，修正后重新编译。
