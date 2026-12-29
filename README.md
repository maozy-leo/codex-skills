# codex-skills

这里收录可单独安装的 Codex 技能。每个技能都放在 `skills/<技能名>/` 下，包含 `SKILL.md` 和运行所需的脚本、模板等资源。

## 技能目录

| 技能 | 用途 | 使用指南 |
| --- | --- | --- |
| [Homework Compiler](skills/homework-compiler/) | 匹配作业题目与手写解答，整理为 LaTeX，用 XeLaTeX 编译并检查 PDF。 | [依赖、示例与常见问题](docs/homework-compiler.md) |
| [北大 Beamer 幻灯片](skills/pku-beamer-slides/) | 基于 [inFaaa/PKU-Beamer-Theme](https://github.com/inFaaa/PKU-Beamer-Theme) 制作课程展示、组会报告和答辩幻灯片，交付 LaTeX 工程与 PDF。 | [新建、修改与编译](skills/pku-beamer-slides/SKILL.md) |
| [北大教学网助手](skills/pku-course-sync/) | 查看作业要求，按需下载作业附件和老师另发的资料，用 Bark 提醒公告和截止时间，增量整理课件，将 PPTX 转为 PDF，批量下载回放。 | [命令、定时配置与故障处理](skills/pku-course-sync/SKILL.md) |
| [Quant Lab 金融研究](skills/quant-lab-research/) | 用沪深日线做回测、预测和约束配置，支持只读 SQL、隔离 Python 脚本和报告归档。 | [安装本地 MCP 与 Skill](https://github.com/maozy-leo/GroupAssignment_FinancialDataAnalysis/blob/financial-research-platform/Final_Project/README.md#接入-codex) |

## 安装

在 Codex 中用 `$skill-installer` 指定需要的技能目录。

```text
$skill-installer 请从 https://github.com/maozy-leo/codex-skills/tree/main/skills/homework-compiler 安装 homework-compiler
$skill-installer 请从 https://github.com/maozy-leo/codex-skills/tree/main/skills/pku-beamer-slides 安装 pku-beamer-slides
```

也可以手动安装到当前用户的所有项目。

```bash
git clone https://github.com/maozy-leo/codex-skills.git
mkdir -p ~/.agents/skills
cp -R codex-skills/skills/homework-compiler ~/.agents/skills/
```

如果只想在一个项目中使用，请将上面两处 `~/.agents/skills` 换成目标项目根目录下的 `.agents/skills`。手动安装后，更新时在仓库中执行 `git pull --ff-only`，再复制对应的技能目录。

## 调用

### Homework Compiler

安装后重启 Codex，按[使用指南](docs/homework-compiler.md)准备好 XeLaTeX 等依赖。上传题目与手写解答后，可以这样调用。

```text
使用 $homework-compiler，把 questions.pdf 和 solutions.pdf 整理成英文作业 PDF，并保留 LaTeX 源文件。
```

### 北大 Beamer 幻灯片

**模板来源**　感谢 [inFaaa/PKU-Beamer-Theme](https://github.com/inFaaa/PKU-Beamer-Theme) 提供北京大学 Beamer 主题。新工程使用原仓库 [`bdec7b9`](https://github.com/inFaaa/PKU-Beamer-Theme/tree/bdec7b9a8102a019ffdff670b3f96469ffb094ae) 的 `PekingU.sty` 和 `pic/PKU_logo.png`，保留 16:9 版式、单行章节导航、双色红页脚和自动章节过渡页。本技能提供独立的 [LaTeX 示例](skills/pku-beamer-slides/assets/slide.tex) 和工程创建、编译检查脚本。

```text
用 $pku-beamer-slides 把这篇论文做成 12 分钟的中文组会报告，重点讲方法与实验结果，给我 PDF 和能在 Overleaf 上编译的源码包。
用 $pku-beamer-slides 修改现有的 slide.tex，拆分过长的推导，保留原来的引用和章节导航。
用 $pku-beamer-slides 做一份带逐页讲稿的组会报告，给听众分发原版 PDF，我用 TexStage 演讲。
```

本地编译使用 XeLaTeX 和 latexmk。示例需要 Beamer、ctex、Fandol、booktabs 和 PGFPlots 1.18，有文献时还需 BibTeX。首次新建工程用 curl 从上游获取主题与校徽，校验 SHA-256 后缓存，后续可离线复用。已有该版本的本地仓库时，也可将其路径作为第二个参数传给 `new_slides.sh`。

在本仓库根目录运行以下命令即可编译示例。生成的 PDF 位于 `output/demo/build/slide.pdf`。上传到 Overleaf 时保留 `slide.tex`、`PekingU.sty` 和 `pic/`，选择 XeLaTeX。

```bash
bash skills/pku-beamer-slides/scripts/new_slides.sh output/demo
bash skills/pku-beamer-slides/scripts/compile_slides.sh output/demo/slide.tex
```

有讲稿时，在主文件旁按 [TexStage 格式](skills/pku-beamer-slides/SKILL.md#逐页讲稿与-texstage) 准备 `slide.notes.json`，同一条编译命令会保留原版并额外生成 `build/slide-texstage.pdf`。讲稿按 PDF 实际页序嵌入，包含封面、章节过渡和分步显示。仅讲稿版需要 Python 与 `pypdf>=6,<7`，可用 `PYTHON` 指定解释器。没有讲稿时只生成原版。

### 北大教学网助手

在 macOS 或 Linux 上使用 Python 3.11+ 和 [maozy-leo/pku3b](https://github.com/maozy-leo/pku3b)。定时归档课件时按类型和文件名排除作业。回放需要 ffmpeg，转换 PPTX 需要 LibreOffice。初次安装可以执行以下命令，已有配置的账号跳过初始化步骤。

```bash
cargo install --git https://github.com/maozy-leo/pku3b --locked
pku3b init
pku3b bark init
```

```text
用 $pku-course-sync 预览本学期待归档课件，不下载作业附件。
用 $pku-course-sync 查看统计学习第三次作业的要求，把题目和老师另发的数据集下载到这次作业的目录。
用 $pku-course-sync 下载我当前提交的第三次统计学习作业，单独保存。
用 $pku-course-sync 只下载概率论 11 月的全部回放。
```

查询作业和公告需要 `pku3b a ls --help` 和 `pku3b ann ls --help` 支持 `--cache-policy`。手动查询默认联网刷新，每小时的 `alerts --apply` 优先使用一小时内的缓存。两种查询都会复用有效登录。旧版用户可用上面的 `cargo install` 命令更新 pku3b。

作业附件只通过手动任务 `homework` 按需下载。提醒和课件归档不会调用该任务。下载本人当前提交的文件需要 `pku3b a down-sub`。技能不提交作业。

录像默认直接保存到 `~/Downloads/`。课件原件和转换结果默认归档到 `~/Desktop/files`。显式指定 `--root 路径` 时，录像和课件均按学期和课程分目录归档。

课件、作业附件、本人提交和回放下载结束后自动清理本批次的临时缓存，保留登录会话、同步记录和其他任务的缓存。每条录像保存并写入同步记录后，立即清理对应的原始分片缓存、TS 分片、合并文件和播放清单。失败的录像保留分片供续传。

安装 Skill 本身不会创建定时任务。启用提醒后，课程和标题等摘要会发送到 [Bark 官方推送服务](https://github.com/Finb/Bark/blob/master/docs/en-us/tutorial.md)。设备密钥只在本机配置，无需发到聊天里。
