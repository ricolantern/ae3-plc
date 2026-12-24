## Application decisions made for Rev 18

- **C7b's §5 "Delete a record" exception is labelled *candidate correction (flagged, not applied)*, so that row is unchanged.** The related lint (missing `player_default`) *is* labelled EXTENDS and was applied to §0.1.2 (new item 4) and §5's deliverable list; the two are therefore not reconciled in the safety table.
- **C3** resolved by removal: §7 Step 5 deleted, former Step 6 renumbered to Step 5; inbound references in §0.2 and §4 updated.
- **C6 names "§6.6 Step 2"; §6.6 has no numbered steps** — applied to §7 Step 2, the registry-identity step §6.6 points to.
- **C5** is labelled optional; applied as a one-line correction at unchanged grade.
- **Baseline §6.8 pointed at a nonexistent "§0.1.2 item 4"** for the `_origin` lint (it is item 3). With the new lint taking item 4, §6.8 now points at item 3.
- **Part 2 (ranked callee list) carries no labelled target and is explicitly unanalysed** — not folded into §7 or §0.2. §7's ordering changed only where C4's dependency note required it.
- **C7b's optional data check** names no target section; not added as a task, so the affected claims stay graded operator-observed.
- Engine mechanics from the supplied items (chunk assembly, gating fields, caching, marshalling) were dropped as function-operation detail with no format consequence; only format-relevant conclusions were carried, in the report's usual terse style.

---

# Carry-forward items for the report

**Scope note:** every finding below comes from decompiled engine code or from the operator's own observation of decompiled Lua. **Nothing in this set is tied to a raw `.plc` buffer.** All string geometry discussed is engine-side or script-side; where it corroborates a file-format rule it is inference, not proof. Grades are stated per item.

---

### C1. `player_spawn_tag` is an engine-inserted registry key — §5 and §6.9 EXTEND

Both halves of this key's lifecycle are now visible, and they are **different functions**:

- **Insert side — `FUN_004DDFA4`.** Assembles `"player_spawn_tag"` as three `strncpy` chunks (`"play"` / `"er_s"` / `"pawn_tag"`) with everything past the last chunk explicitly zeroed to slot width, then inserts it into the registry via a hash-insert callee, storing as its value the **address of a field in the area descriptor** (`param_1 + 0x30`) — not a string. The insert is **gated**: it runs only when the descriptor's mode int at `+0x54` is not `2`. When mode is `2`, the key is never inserted.
- **Lookup side — `FUN_00203E54`.** Queries that key and returns the literal `"player_default"` when the resolved block is all zero. The mode-`2` gate is therefore a concrete explanation of when the fallback fires.

**What it is not:** not a Lua property name (absent from the schema fetched by `FUN_001BCF30`); not a class name (absent from the dispatch catalogue in `FUN_0021498C`); not a record present in any supplied `.plc` dump.

**Impact:**
- **§6.6 — narrows, for this key pair only.** Both the insert (`FUN_004DDFA4`) and the lookup (`FUN_00203E54`) derive their table from the same holder, `FUN_00271764`. So for `player_spawn_tag` specifically, insert and read address one table instance. This says nothing about whether that table is the one `FUN_00518AA8` fills with `.plc` records, so §6.6 stays open overall.
- **§5 → "Rename an anchor" row.** The precautionary advice to avoid any `<something>_spawn_tag` shape is no longer hypothetical: `player_spawn_tag` is a concrete instance of that shape which the engine both inserts and queries. Strengthen the wording on that basis. Collision consequences stay §6.6-conditional.
- **§6.9 → the spawn-tag naming convention sentence.** `player_spawn_tag` is demonstrably **inserted and queried**; the convention itself keeps its "unproven" grade, since whether an authored `.plc` record carrying that name collides stays §6.6-conditional.

---

### C2. §5 padding row — `"player_spawn_tag"` has two independent construction sites

The report's §5 attribution of `"player_spawn_tag"` to `FUN_004DDFA4` is **correct as written** — that function assembles it with the chunk-plus-zero-fill idiom. `FUN_00203E54` is a **second, independent site** that assembles the same literal, on the lookup side.

**Impact:**
- **§5 → padding-warning row.** Add `FUN_00203E54` as a second instance alongside `FUN_004DDFA4`; do not replace the existing attribution. Both are genuine constructions of the same string.
- **§5 → `"ape_mgs"` attribution confirmed correct.** `FUN_004DDFA4` assembles `"ape_mgs"` with the same chunk-plus-zero-fill idiom, so that entry in the row stands as written. `"game_mode"` (`FUN_00236878`) remains a separate site.
- No status change. The row's warning stands: all instances are engine-side, and none shows how *file* bytes past a NUL were produced.

---

### C3. §7 Step 5 is complete

Step 5 reads: *"The `"spawn_tag"` handoff (§6.9) — examine `FUN_00203e54`, then `FUN_0036ce20`."* Both functions have been examined.

**Impact:** **§7 → Step 5: mark complete or remove.** Its entire content is discharged, and the §6.9 unknowns it targeted are resolved by C7a.

---

### C4. Engine-side name slots are built as complete zero-padded 32-byte blocks — §5 EXTENDS, §6.2 stays open

Five engine-side instances of "assemble fixed chunks, then explicitly zero every remaining slot byte", joining the two already in §5:

- `FUN_00203e54` — `"player_spawn_tag"`: fixed-width copy plus explicit zeroing of all remaining bytes.
- `FUN_0020d514` — `"_origin"`: same shape.
- `FUN_005e30b4` — `"default"`: same shape.
- `FUN_001bcf30` — default blocks for every string property packed through `FUN_0035ab88`, including an empty-string default reused across ~50 properties.
- `FUN_0020d70c` — the **miss path explicitly zeroes all eight words** of the destination block.

**Impact:** §5's padding warning gains corroborating instances but is **not resolved** — all of these are engine-side, none shows how *file* bytes past a NUL were produced. §6.2 stays open. The `"player_spawn_tag"` instance is confirmed by C2: add `FUN_00203E54` alongside `FUN_004DDFA4` rather than replacing it.

**Dependency note worth adding to §6.2 / §7 Step 1:** there is a valid deductive chain that would close §6.2 — full-equality matching in `FUN_0036d6f4`, 32-byte key copying in `FUN_0036d610`, Lua-side values packed as 32-byte blocks in `FUN_0020d70c`, file-side slots zero-filled per §3.3, and tag matching working in practice — **but its load-bearing premise is §6.6** (that the packed block ever becomes a registry key). Therefore: *settling registry identity would also settle name padding.* This changes how the two open questions relate and argues for doing §6.6 first.

---

### C5. §2 call-graph proximity bullet — imprecise, optional correction

`FUN_004DDFA4`'s body calls `FUN_0022D7B4` and `FUN_00204154` directly, but **not** `FUN_00203F9C`. §2 states all three are called from it.

**Impact:** §2's proximity bullet is graded "medium — proximity only" and proves nothing, so no conclusion changes. Optional one-line correction at most.

---

### C6. §6.6 Step 2 — framing weakened

`FUN_002715B0` and `FUN_00270B24` are called from the per-area loader (`FUN_004DDFA4`), on the normal and boss paths respectively — not from a hash context.

**Impact:** §6.6 Step 2 lists them as candidates for "connect definitions to the same hash module"; that framing is weakened. Minor.

---

### C7. `setupArea` handoff resolved, and `player_default` is a real `.plc` record

**C7a. §6.9 resolves.** `setupArea` receives exactly one options table containing the field `spawn_tag`, whose value is a string naming a spawn anchor for the player (operator observation). Code side: `FUN_00203e54` looks up the key `player_spawn_tag`, caches the resolved 32-byte block into statics, and returns either that block or the literal `"player_default"` when every byte of the block is zero; `FUN_0036ce20` marshals the result as a key/value pair list into the Lua call.

**C7b. `player_default` semantics — operator-supplied, changes §2 and §5.** The literal `"player_default"` used as the C-side fallback is **not merely a string constant**: it names a **manually authored record present in every `.plc` file**, serving as the default player spawn point for a stage. Area transitions can forward a different spawn string to the next area, which dictates where the player spawns there; absent that, the default applies again.

- **§2 known semantics — EXTENDS.** Upgrade `player_default` from "default player spawn" to: *a record present in every `.plc`, manually authored by the developers, serving as the default player spawn point for a stage; area transitions may forward a different spawn string for the next area, otherwise the default applies.*
- **§5 — CANDIDATE CORRECTION (flagged, not applied).** The blanket row *"Delete a record — Safe for game stability; silently removes the entity"* needs an **exception for `player_default`**. Deleting or renaming it removes the fallback target for the default player spawn, so it is not safe in the same sense as an orphan record. Evidence: the C-side fallback literal in `FUN_00203E54`, plus operator observation of universal presence. Grade: code-supported for the fallback literal; operator-observed for universal presence across files.
- **§5 cross-reference deliverable / §0.1.2 — EXTENDS.** Add a lint warning if `player_default` is **absent** from a `.plc`, since its absence is not representable in shipped data. This is the inverse of the existing `_origin` lint.
- **Anti-conflation note.** This default-spawn mechanism is an explicitly authored record. It is unrelated to `_origin`, and `_origin`'s purpose remains open per §6.8.
- **Optional data check.** The report evidences `player_default` only in `plane_a` (record base `0x18b0`). Confirming its presence in `travel_b`, `snowfesta_f` and `castle_f` would upgrade the universal-presence claim from operator-observed to data-verified across all four samples.

**C7c. Transition spawn forwarding — operator-confirmed.** From decompiled `.luc`: `next_area_name` accepts **area folder identifier strings** (e.g. `plane_a`, `plane_b`), and `next_spawn_name` refers to a **spawn anchor present in the `.plc`** (e.g. `player_a1`). Code-side correlate: the `ChangeArea` class branch in `FUN_0021498C` fetches both properties.

**Grade:** operator-observed proven behaviour for the two value types; code-side correlate for the property names. Not tied to raw `.plc` bytes.

**Impact:**
- **C7b's transition-forwarding claim gains support.** The mechanism is the `ChangeArea` entity's `next_spawn_name` property, whose values are `.plc` record names.
- **No cross-file validation is proposed.** Whether a forwarded spawn name exists in the destination area is engine behaviour and is left to author error. The tool does not cross-check files, so this produces no lint, no report change to §5's dangling-reference bullet, and no change to §5's rename-safety row.

---

# Part 2 — Ranked callee list (not yet analysed)

Ranked by value to the goal of converting `.plc` to JSON and back. Engine-internal targets that cannot change a file-format rule are excluded.

| # | Target | Why it matters |
|---|---|---|
| 1 | **`FUN_0035AB88`** | The 32-byte slot packer. Closes §6.2 / §7 Step 1 — the only item that gates authoring. Four call-site families are documented (C literals, config properties, Lua table values, class strings) and the destination width is caller-stated, so only its body remains. Determines whether bytes past a NUL are zero-filled on a hit. |
| 2 | **`FUN_0022D7B4` → `FUN_00272294` → `FUN_00518AA8` register carry** | §7 Step 3 / §6.7 provenance. Until pinned, every code-side conclusion about the file layout stays "layout-supported, not proven for the file". `FUN_004DDFA4` calls `FUN_0022D7B4` directly, so the carry is traceable from the per-area loader. |
| 3 | **`FUN_00518E94`** | §4 / §7 Step 4 — downstream semantics of `unknown_+0x70` and the `+0x60…+0x6C` group. The main remaining field-semantics gap; editing those fields safely depends on it. |
| 4 | **Writers / initialisers of `DAT_00649D60`, and of `FUN_00271764`'s holder** | §6.6's crux, and per C4's dependency note it also gates §6.2. If neither holder is the table `FUN_00518AA8` fills, several code-side conclusions about resolution lose their support. |
| 5 | **`FUN_0036D498`** | §7 Step 2's bucket-array-base candidate correction. The wrapper-side `+4` derivation is seen on two paths, making this the likely resolution. |
| 6 | **`FUN_00271710`** | The report's other documented access path to the registry. Independent handle on §6.6 and on whether the two holders converge. |
| 7 | **Contents of `DAT_00719200` / `DAT_00719210`, and other users of the `"orgin"` literal** | §6.8 reserved-name census. Cheap data reads; needed to complete the list of names that occupy or resemble the tag namespace alongside `_origin` and `player_spawn_tag`. |
| 8 | **`FUN_0036F1EC`** | Node-pool allocator at `bucket_base + 0x200`. Settles pool geometry and reuse policy, relevant to §3.10.2's converter note about not conflating record slots with hash nodes. |

**Suggested ordering rationale:** items 1 and 4 are the two that unblock report changes rather than merely adding evidence, and C4's dependency note means 4 should precede further work on 1. Item 2 is the only one that can upgrade code-side claims to file-side proof. Items 3, 5–8 are refinement.