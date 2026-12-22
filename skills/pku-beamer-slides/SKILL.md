---
name: pku-beamer-slides
description: 用北京大学 PKU-Beamer-Theme 制作、修改和编译 LaTeX 幻灯片，交付可编辑工程和 PDF。有逐页讲稿时同时生成原版和带 TexStage 讲者笔记的 PDF。用于北大模板的课程展示、组会、学术报告、开题与答辩，从论文、笔记或大纲生成 Beamer slides，以及修改使用 PekingU.sty 的现有演示稿。也适用于未另指定主题的 LaTeX Beamer 幻灯片请求。
---

# 北大 Beamer 幻灯片

以 [inFaaa/PKU-Beamer-Theme](https://github.com/inFaaa/PKU-Beamer-Theme) 的 [bdec7b9](https://github.com/inFaaa/PKU-Beamer-Theme/tree/bdec7b9a8102a019ffdff670b3f96469ffb094ae) 为默认主题。按用户指定的语言、时长、页数和交付形式制作。已有项目以原工程为准。

## 准备工程

- 修改已有报告时，先找主文件、`\input`、素材和文献库。保留已有定制、标签与引用键，直接修改用户指定的部分。不要在已有目录重新初始化。
- 新建时，在工作区选一个尚不存在的工程目录。将以下命令中的 `$SKILL` 设为本文件所在目录，`$PROJECT` 设为工程目录。用 Bash 运行脚本，无需可执行权限。

```bash
bash "$SKILL/scripts/new_slides.sh" "$PROJECT"
```

[初始化脚本](scripts/new_slides.sh) 复制 [slide.tex](assets/slide.tex)、原版 `PekingU.sty` 和 `pic/PKU_logo.png`。默认从本机缓存读取后两项，缺少时用 `curl` 从固定版本下载并校验 SHA-256。缓存位于 `${XDG_CACHE_HOME:-$HOME/.cache}/pku-beamer-slides/<提交号>/`。在没有缓存的离线环境中，传入该版本的本地仓库根目录作为第二个参数。若校验失败，核对本地版本，不要跳过校验。

```bash
bash "$SKILL/scripts/new_slides.sh" "$PROJECT" "/path/to/PKU-Beamer-Theme"
```

## 编写与排版

1. 读完材料，围绕听众需要理解的问题安排章节。论文汇报要保留核心假设、证据、对照和局限。把核心论证写进正文，按时长决定是否将长推导或补充实验放到附录。只在缺失信息会改变报告内容时追问。
2. 新工程的抛硬币案例用于演示排版。写正式报告时替换整个案例，包括短标题、页脚、署名、日期和图表。没有提供的作者、院系和日期可置空，勿编造身份、数值或文献。
3. 保留 `aspectratio=169`、`\usepackage[fontset=fandol]{ctex}`、`\usepackage{PekingU}` 与封面校徽，除非用户另有要求。Fandol 避免 macOS 自动选中缺失的 STHeiti。正文用主题默认字号，标题突出本页的问题或发现。
4. 顶栏只有一行。用 `\section[短节名]{完整章名}`、`\title[短标题]{完整标题}` 和 `\author[短署名]{完整名单}` 控制顶栏和页脚。每个 `\section` 自动生成一张不计入页脚总数的过渡页，`\subsection` 不生成。无须再插入同样的过渡页。按 PDF 总页数交付时，把封面、过渡页和分步显示都算入，必要时在载入主题后用 `\AtBeginSection[]{}` 关闭自动过渡页。
5. 公式用可编辑的 LaTeX，在 `aligned` 或 `align*` 中按等号断行。数据表用 `booktabs`，保留单位、精度和样本范围。图表用原始素材或根据数据绘制，避免把整页论文截图当幻灯片。分栏用 `columns` 的 `onlytextwidth` 选项，图片同时设置 `width=\linewidth,height=.60\textheight,keepaspectratio`。代码页用 `[fragile]`。内容过密先删冗余或拆页。
6. 引用具体论文、数据或外部图片时，保留可追溯出处。需要 BibTeX 时将已核对条目放入 `ref.bib`，正文用 `\cite{key}`，末尾用 `[allowframebreaks]` 的文献页加载 `\bibliographystyle{alpha}` 和 `\bibliography{ref}`。无引用时省略文献页。

## 逐页讲稿与 TexStage

有随报告制作或用户提供的讲稿时，交付两份 PDF。保留 TeX 直接编译的原版，另在副本中逐页嵌入 TexStage 讲者笔记。没有讲稿时只交付原版，无需为生成第二版编写讲稿或创建空文件。

1. 先编译并查看最终 PDF。按实际页面顺序把讲稿全文分配到每页，包括封面、自动过渡页、分步显示和附录。以每一步已显示的内容为准，避免提前透露后续内容。页脚编号和 `frame` 数都可能少于 PDF 页数。增删或调整页面后重新核对对应关系。
2. 在主文件旁写同名的 UTF-8 文件，如 `slide.tex` 对应 `slide.notes.json`。使用 TexStage 的导出格式，`notes` 的键从 `"0"` 开始，每个实际页面对应一段非空纯文本。保留讲稿中的段落和换行，使用适合直接朗读的文字。若另有用户要求的讲稿文件，两处使用同一份定稿。

```json
{
  "comment": "",
  "notes": {
    "0": "先请大家猜一猜。\n要让标准误减半，抛硬币的次数翻倍够吗？",
    "1": "我们先比较两组实验，看看正面频率会怎样波动。"
  }
}
```

3. 运行下方同一条编译命令。脚本检测到同名讲稿后自动运行 [嵌入脚本](scripts/embed_texstage.py)，核对页码、文本和隐藏标志，生成 `build/slide-texstage.pdf`。只修改讲稿也要重跑。缺页、空白、重复或多余的页码会导致构建失败，修正后再交付。仅此步骤需要 Python 及 `pypdf>=6,<7`，默认优先使用 Codex 自带环境，也可用 `PYTHON` 指定解释器绝对路径。

## 编译、检查和交付

[编译脚本](scripts/compile_slides.sh) 用 `latexmk` 驱动 XeLaTeX，自动补齐导航、页码和引用。示例依赖 Beamer、ctex、Fandol、booktabs 与 PGFPlots 1.18。运行命令时将主文件名换成实际文件名。

```bash
bash "$SKILL/scripts/compile_slides.sh" "$PROJECT/slide.tex"
pdfinfo "$PROJECT/build/slide.pdf"
pdftoppm -png -scale-to 1440 "$PROJECT/build/slide.pdf" "$PROJECT/build/page"
```

- 脚本在编译失败、发现缺字、盒子溢出或引用未解析时返回非零。查看最新的 `build/slide.log`，修正后重新编译。缺少 `latexmk` 时，在工程内连续运行两次 `xelatex -no-shell-escape -halt-on-error slide.tex`。使用 BibTeX 时，在第一遍后运行 `bibtex slide`，再跑两遍 XeLaTeX。手动编译的文件位于工程根目录，另行检查日志。
- 手动编译且有讲稿时，用装有 `pypdf` 的解释器运行 `python3 "$SKILL/scripts/embed_texstage.py" "$PROJECT/slide.pdf" "$PROJECT/slide.notes.json"`。若嵌入失败，修正错误并重试，勿将旧的批注版当成本次成果。
- 逐页看最新 PDF，核对中文、上下标、图轴、图注、截断、导航和页脚。按原始材料核对公式、数字和引用。修改后重新渲染，尤其留意旧版本多出的页面。
- 默认交付 PDF 和独立可编译的源码目录或 ZIP，保留主文件、主题、图片、实际用到的子文件和文献库，使用相对路径。排除 `build/`、缓存、预览图和无关原始资料。只要求源码时尊重范围。若本机无法编译，交付可用源码并说清缺少的依赖与尚未完成的检查。
- 有讲稿时保留可编辑的 `.notes.json`，交付时明确区分「原版」和「TexStage 讲稿版」。后者的隐藏批注可被读取，向听众分发时使用原版。无讲稿时只取本次编译的原版，避免用通配符收集旧 PDF。
