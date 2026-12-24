## Goal
Locate and characterize code that parses or directly handles `.plc` records. End goal: round-trip `.plc` -> JSON -> valid `.plc`.

## Rules
- **Evidence = decompiled body only.** Disregard Ghidra names/comments/inferred signatures; anything not in `FUN_{address}` form was assessed elsewhere without its context. If decompilation is incomplete (undefined vars/regs), name which conclusions that weakens.
- **Proof != implication.** State what the code *proves* vs. what the report merely *implies*. On conflict, flag as candidate correction with evidence -- never reconcile silently, never quietly downgrade a `RESOLVED` item.
- **Provenance.** If an argument can't be tied to the raw `.plc` buffer (or a named file), say so, and note whether it's a decoded intermediate mirroring the layout. Offset-pattern match = high-confidence inference, not proof.
- **Stop-loss.** Max 2 checks per field, then mark `unknown_0xXX` + top 1-2 hypotheses and move on. Anchor math to a record base (`rec = base + offsets[i]`); don't recompute absolute addresses or re-derive hex facts settled in the report.
- **Triage.** A function that does not touch `.plc` data still fills the full template -- all fields, in order. Only the content changes: RELEVANCE: NONE, IMPACT: no change, DESC one clause. No extended analysis, no stretched relevance to fill the slot.

## Per function
`FUN_{address}` = never assessed. Every function gets a new name regardless of relevance. Names/descriptions must be system-contextual, not literal ("registry_insert_entities", not "foreach_insert_struct32"). Some symbols deviate from the `FUN_` prefix but still end in an address -- same rules. Names are session-local convenience; all cross-references stay anchored to `FUN_{address}`.

The template below applies to every function, relevant or not: all fields present, in this order. Scale DESC length to relevance; never drop or merge fields.

```
### {descriptive_name}_{address}
DESC: {standalone Ghidra comment on this function's role in the batch. No report references.}
RELEVANCE: {HIGH|MEDIUM|LOW|NONE} -- {evidence; if offsets match the report's record layout, list which and whether they agree/diverge}
IMPACT: {resolves|contradicts|extends|no change} -- {section(s) + how + new open question. Brief.}
```

## Batch close
After all blocks, emit exactly once:

```
### CALLEES (consolidated, ranked)
{FUN_{address} -- what each would settle. Skip addresses already assessed this chat.}
### CARRY-FORWARD
{contradictions + unresolved fields to carry into the report update}
```

## Report
Consult its "Unknown Fields", "Open Questions", and "Next Steps" sections.

First response: `OK` only -- no analysis until functions arrive.

``````
insert report
``````
