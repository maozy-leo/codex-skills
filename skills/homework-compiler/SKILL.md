---
name: homework-compiler
description: Convert assignment questions plus handwritten PDF or image solutions into a polished, compiled homework PDF. Use when the user wants faithful transcription, problem–solution matching, LaTeX cleanup, and local TeX compilation; do not use to generate missing solution ideas.
---

# Homework Compiler

Produce a `.tex` source and its successfully compiled `.pdf`. Treat the handwritten work as the authority for the solution's reasoning, even when it appears mathematically wrong.

## Inputs and confirmation

Require both:

- the assignment questions, normally a PDF;
- the handwritten solutions, normally a PDF or one or more images.

Before drafting the final document, propose and obtain explicit user confirmation of these two title-page fields in one concise message:

- homework title: infer `{course name} {assignment number}` when possible, for example `Advanced Statistics Assignment 1`;
- author line: infer `{name}\quad{student ID}` from available context.

Do not silently use uncertain values. If either field cannot be inferred, ask for it. Default to the English template unless the user explicitly requests the Chinese template. Do not choose the Chinese template merely because the source material is Chinese.

The AI disclosure also needs the Skill URL and model name. Both templates default to `https://github.com/maozy-leo/codex-skills/tree/main/skills/homework-compiler`. Keep this URL without requesting user confirmation. Use the actual model name when available, and never ship `SKILL-URL`, `MODEL-NAME`, or another unresolved placeholder.

## Source inspection and matching

1. Verify a local TeX compiler before transcription. Require `xelatex` and preferably `latexmk`; stop and explain the dependency if `xelatex` is absent.
2. Render every page of each input PDF to images at a legible resolution and inspect every supplied image. Use text extraction only as an aid: page images are authoritative for handwriting, formulas, diagrams, marginal insertions, and crossed-out work.
3. Build an internal mapping from each source question to its handwritten answer using original labels, content, page order, and mathematical context. Resolve correspondence before renumbering.
4. Report missing questions, missing answers, duplicate labels, or genuinely ambiguous handwriting. Ask the user about any ambiguity that could change mathematical meaning; identify the source page and the competing readings. Never invent omitted derivations or answers.
5. In the output, number included pairs sequentially as `Problem 1`, `Problem 2`, and so on, regardless of the original numbering. Preserve the correct question–answer correspondence.

## Transcription policy

- Preserve the handwritten solution's core ideas, method, derivation order, conclusions, and substantive content. Do not silently repair mathematical errors or replace the work with a better solution.
- Clean up fragmented prose, grammar, layout, and inconsistent notation when doing so does not change mathematical meaning. Expand only connective wording needed to make the existing reasoning readable.
- Preserve meaningful figures, tables, and diagrams. Recreate simple mathematical diagrams in suitable LaTeX only when faithful; otherwise crop and include the relevant source image at a readable size.
- Do not add an answer for an unsolved problem. If the user chooses to include it, label the solution honestly rather than generating one.
- Use a `note` environment only for remarks actually supported by the source or explicitly requested by the user. Omit it otherwise.

## LaTeX conventions

Use the selected asset as the base without weakening its packages, page settings, spacing, shaded problem environment, or title structure:

- English: [assets/template-en.tex](assets/template-en.tex)
- Chinese, only on explicit request: [assets/template-zh.tex](assets/template-zh.tex)

Replace the marked title, author, body, and model name fields. Escape LaTeX-special characters in prose and metadata. Keep each question in `problem` immediately followed by its matching `solution`.

Apply these conventions consistently while preserving the author's intended notation:

- variables are italic; ordinary text and named functions/operators are upright (`\text{}`, `\mathrm{}`, or `\operatorname{}`);
- write integration differentials as `f(x)\,\mathrm{d}x` and use an upright `\mathrm{d}` for differentials generally;
- size delimiters with `\left`/`\right` or an appropriate manual size;
- use `\mathbb` for number systems, expectation, and probability, such as `\mathbb{R}`, `\mathbb{E}`, and `\mathbb{P}`;
- use `\mathbf` for vectors, `pmatrix` for matrices, `cases` for piecewise definitions, and `^{\top}` for transpose;
- break long displays with `align`, `aligned`, `gather`, or `multline`; align at meaningful relations and avoid overfull lines.

## Compile and verify

Run [scripts/compile_homework.sh](scripts/compile_homework.sh) with Bash because ZIP installations can omit the executable bit. Resolve the script relative to this skill directory and run `bash "<skill-dir>/scripts/compile_homework.sh" INPUT.tex [OUTPUT.pdf]`. Compilation with XeLaTeX is mandatory.

Then:

1. inspect the log for errors, missing references, missing glyphs, and overfull boxes that affect readability;
2. render the resulting PDF to page images and visually inspect every page for clipped content, bad line breaks, unreadable figures, malformed formulas, blank pages, and title/disclosure layout;
3. compare every rendered problem–solution pair against the source mapping;
4. revise and repeat compilation until the PDF is clean.

Deliver the PDF and `.tex` source, briefly noting any unresolved source ambiguity. The final page must contain an AI-use disclosure in the document's language. Use both disclosures only for a bilingual document. State that the model organized, formatted, and improved language only, and did not generate the core solution ideas.
