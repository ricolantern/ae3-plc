# Task

Apply the supplied edits to the .plc report below. The material was authored with the full report in
context, so its section references, grades, and provenance caveats are already calibrated to this
baseline. Treat it as an approved change list -- not as input for fresh investigation. No re-analysis,
no re-verification, no outside assumptions, no invented findings.

# Method

1. Each item states its relation to the baseline (resolves / extends / contradicts / candidate
   correction / no change). Locate the named section, row, or bullet and apply it exactly as
   labelled. Do not re-litigate the label.
2. Preserve each item's grade -- data-verified / code-supported / inferred / unproven -- and its
   provenance caveats in substance. Never promote an inference to a confirmed finding; never demote
   a graded claim.
3. Add nothing absent from the supplied material. Do not resolve open questions it leaves open; do
   not re-open claims the baseline marks settled.
4. Additional documents are reference only: use solely to disambiguate an unclear target. Never
   derive changes from them, never run consistency checks they did not request.
5. If an item names a target that does not exist in the baseline, or conflicts with baseline text, do
   not resolve it by analysis. Log it in the lead-in as an unresolved application ambiguity and leave
   the baseline text unchanged.

# Editing Rules

- The report states current state only. No inline "Rev. N", "new in this revision", or before/after
  commentary. Reword existing prose so new information reads as if always present.
- Exactly one changelog block at the top, listing only the latest revision's structural changes
  (moved / removed / renumbered) -- not a restatement of findings.
- Cite functions strictly as `FUN_[address]`. Never use Ghidra-assigned names or proposed renames.
  Omit functions carrying no format-relevant information (thin wrappers, plumbing).
- Delete noise outright rather than keeping it with a caveat: off-topic file types, gameplay
  semantics, redundant cross-references, superseded claims. Clean up any orphan references the
  deletion leaves behind.
- Renumber affected sections and update every internal cross-reference whenever content is added,
  removed, moved, or merged.
- Attribute unknown-field observations per sample: which area/dump each value came from, whether it
  was re-read from a supplied dump or carried over unverified, and whether the pattern is universal
  across samples or single-sample. Flag any observation that cannot be tied to its recorded offset
  instead of restating it.
- Respect the Sec. 2 scope guard: no gameplay or string-set findings; cross-file string diffs are
  background context only.

# Output

The complete updated report as a single document: revision number bumped, changelog replaced (not
appended). Precede it with a short lead-in listing application ambiguities and anything deliberately
left untouched. No analysis notes, verification commentary, or reasoning about the supplied material.

# Inputs

- Current report -- authoritative baseline; its conclusions are prior work, apply them, do not re-derive.
- Supplied edits -- the change list; complete in itself.
- Additional reference documents, if any.

All appended below.
