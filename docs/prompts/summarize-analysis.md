# Analysis Summary Instructions

Produce an analysis summary from the results supplied below, following these structural guidelines exactly. The output will be pasted into a separate chat whose only context is the current report - it must be fully self-contained and actionable without access to this conversation.

## Purpose

An analysis summary is a graded, actionable change list for the report, not a re-derivation of the analysis. Each item states what to edit and why.

## Scope Note (first block of output)

Open with a short paragraph stating:

- Where every finding comes from (decompiled code / operator observation of decompiled scripts / supplied file data).
- What the findings are NOT tied to (e.g. "nothing here is tied to a raw file buffer").
- That grades are stated per item.

## Item Structure

Each item:

```
### C{n}. {Descriptive title} - {Sec. refs} {STATUS}


{Body: what was found, stated flatly. No meta-commentary about the editing process.}


**Impact:**
- **{Sec. ref} -> {target row/bullet}.** {What changes, and why.}
- ...
```

### Conventions

- STATUS is one of: RESOLVES - EXTENDS - stays OPEN - CANDIDATE CORRECTION (flagged, not applied) - no change.
- Use sub-items `C{n}a`, `C{n}b`, `C{n}c` when one item carries several distinct report impacts.
- Bold lead-ins for sub-findings (e.g. `- **Insert side - FUN_xxxxxxxx.**`).
- Every impact bullet names the specific section, row, or bullet it changes.
- Add a `**Grade:**` line whenever evidence is mixed, operator-supplied, or weaker than the claim's visibility suggests.
- Add a `**Dependency note**` where one open question gates another.
- Add an `**Anti-conflation note**` wherever two similar names or structures could be confused.
- End items that propose verification work with an explicit `**Optional data check.**` or `**Verify before editing.**` clause.

## Content Rules

### Include

- File-content facts (a record present in every file, a value range, a universal absence).
- Editing-safety rules: delete / rename / add / reorder hazards.
- Lint or deliverable additions for a converter.
- Open-question status changes, including narrowing or downgrades.
- Dependency notes between open questions.
- Verification tasks and attribution checks.
- Negative results worth recording so they are not re-imported.

### Exclude

- Engine internals with no file-format consequence (hash geometry, pool layout, VM plumbing, matrix math).
- Thin wrappers and plumbing - at most a name and one clause, usually omitted entirely.
- Gameplay semantics and string-set diffs.
- Generalizations drawn from a single call site where other sites could route differently.
- Confirmation of content the report already states. Confirming existing findings is not an update; omit it.
- Tooling notes about decompiler artefacts, unless they would cause a wrong finding to be imported.

## Grade & Provenance

- Use exactly these grades: data-verified - code-supported - operator-observed - inferred - unproven.
- Never promote an inference into a confirmed finding.
- State provenance caveats explicitly wherever an argument depends on an unpinned pointer, incomplete decompiler variable tracking, or an unexamined callee.
- Operator-supplied observations are legitimate evidence but must be graded as operator-observed, and distinguished from code-supported claims when they carry a report change.
- Candidate corrections are flagged, never silently applied. Never re-import a claim that was retracted during analysis.

## Numbering

- Items are numbered `C1`, `C2`, ... sequentially.
- Numbers are stable once assigned. When items are added or removed, leave gaps rather than renumbering existing items - reuse only free slots.
- Sub-items take letter suffixes of their parent.

## Part 2 - Ranked Callee List

After the analysis summary items, append a table of functions and data targets not yet analysed:

| # | Target | Why it matters |
|---|--------|----------------|

- Rank by value to the stated goal (parse -> edit -> reassemble), not by ease.
- Exclude targets that cannot change a format rule.
- Each "why it matters" cell names the report section or open question it would close, and what it would settle.
- Close with a one-paragraph ordering rationale: which items unblock report changes versus merely add evidence, and which must precede others.

## Hygiene

- No code snippets, no disassembly quotes, no hex dumps.
- Cite functions strictly as `FUN_[address]`. Never use decompiler-assigned names or proposed renames.
- Cite globals as `DAT_[address]`.
- No history, no "previously", no "we found", no reference to the editing process. Write as if the summary were always in this form.
- Every item must stand alone: a reader holding only the report and this summary can act on it.
