# codex-skills

这里收录可单独安装的 Codex 技能。每个技能都放在 `skills/<技能名>/` 下，包含 `SKILL.md` 和运行所需的脚本、模板等资源。

## 技能目录

| 技能 | 用途 | 使用指南 |
| --- | --- | --- |
| [Homework Compiler](skills/homework-compiler/) | 匹配作业题目与手写解答，整理为 LaTeX，用 XeLaTeX 编译并检查 PDF。 | [依赖、示例与常见问题](docs/homework-compiler.md) |

## 安装

在 Codex 中用 `$skill-installer` 指定需要的技能目录。

```text
$skill-installer 请从 https://github.com/maozy-leo/codex-skills/tree/main/skills/homework-compiler 安装 homework-compiler
```

也可以手动安装到当前用户的所有项目。

```bash
git clone https://github.com/maozy-leo/codex-skills.git
mkdir -p ~/.agents/skills
cp -R codex-skills/skills/homework-compiler ~/.agents/skills/
```

如果只想在一个项目中使用，请将上面两处 `~/.agents/skills` 换成目标项目根目录下的 `.agents/skills`。手动安装后，更新时在仓库中执行 `git pull --ff-only`，再复制对应的技能目录。

## 调用

安装后重启 Codex，按[使用指南](docs/homework-compiler.md)准备好 XeLaTeX 等依赖。上传题目与手写解答后，可以这样调用。

```text
使用 $homework-compiler，把 questions.pdf 和 solutions.pdf 整理成英文作业 PDF，并保留 LaTeX 源文件。
```
