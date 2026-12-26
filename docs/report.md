# .plc Format Reverse Engineering Report — Ape Escape 3 (PlayStation 2)


> **Rev. 18.** §7 Step 5 (the `setupArea` handoff) removed as discharged; former Step 6 renumbered to Step 5, with inbound references in §0.2 and §4 updated. §6.9 rescoped to the naming-convention question that remains open. §0.1.2 gains item 4 and §6.8's pointer to it corrected to item 3. §2's known-semantics bullet reworked and its call-graph proximity bullet corrected. No byte-level rule or record-layout finding changed.


---


## 0. Converter Readiness Gate


**Verdict — the converter can be built, and one already exists.** `ae3plc` covers every resolved rule in §0.1.1 except full-width name slots (§0.1.2 item 1), and is reported to round-trip all three original samples byte-for-byte (matching sha256 by its own Tier-0 check). *Grade: tool-reported; not re-run here.* Every rule needed to parse a `.plc` and write supplied files back unchanged is settled across the samples (§1–§3.5, §3.10.1). Nothing open changes file layout, record sizes or slot geometry.


Two caveats:
- **Byte-exactness covers supplied bytes.** Writing back data you did not change is safe. Creating new names — changing a name's length, or filling all 32 bytes of the field — still carries the §5 padding warning until Step 1 explains the writer side. The samples already contain such a slot (§3.3), which today the tool refuses rather than writes.
- **Runtime edit advice is conditional.** How duplicate tags resolve, and what happens when an anchor is renamed at runtime, depends on registry identity (§6.6). Parsing and round-tripping do not depend on it.


### 0.1 Current Implementation


> **Editing rule for this section.** Only work that can be done with facts already in this report belongs in §0.1.2. If an item depends on an open question (§6.x), or on data outside the `.plc` such as matching strings against `.luc` (out of scope per §2 and §3.8), it does not go here. When a todo item is finished, **move it into §0.1.1 and delete it from §0.1.2** — do not cross it out.


#### 0.1.1 Implemented in `ae3plc`


Grades come from the report; the last column says what the code does, read from behaviour rather than comments.


| Rule / structure | Grade | Ref | Status in `ae3plc` |
|---|---|---|---|
| Header = `u32 count`, then `count+1` LE u32 offsets; last entry is a filesize marker, not a record | Data-verified 4/4 samples (`plane_a`: count 328, table end `0x528`) | §3.1 | `parse_plc()` reads the count at `+0x00` and the offsets at stride 4 from byte 4, then loops over `count` entries only, so the marker is never treated as a record. `PlcFile.to_bytes()` rebuilds the header from record sizes on write — the header is not stored in JSON. A marker that does not equal the file size warns; one past the end refuses (exit 3). |
| Zero-pad the header to the next 16-byte boundary before the first record | Confirmed — four samples (8 B, 4 B, 12 B, 8 B) | §3.2 | `PlcFile.standard_header_pad()` computes zero padding to the boundary when writing, and `parse_plc()` keeps whatever bytes sit between the table and record 0. Odd or non-zero padding round-trips through `data.header.header_pad_hex` and raises two warnings. |
| Two `char[32]` name slots per record; the second may be empty and equals the first when populated | Confirmed | §3.3, §3.4 | `_parse_structured_record()` cuts both 32-byte blocks out at `+0x00` and `+0x20`, and `PlcRecord.to_bytes()` writes them back unchanged. The "second name equals the first" pattern is preserved as data, not checked or enforced. |
| **Name slots are fixed-width: read and write all 32 bytes verbatim.** Text ends at the first NUL *or* byte 31; a slot may hold 32 non-NUL bytes with no terminator, and name length never feeds size arithmetic or the offset table | Data-verified (three full-width instances) + code-consistent | §3.3 | `Slot` stores all 32 bytes as read and zero-fills on write, so a longer name costs nothing and changes no offset. The one missing case is a slot with no terminator at all — see §0.1.2 item 1. |
| Record extents come from the offset table and are always multiples of 0x20 — never infer them | Data-verified | §3.5 | `parse_plc()` takes each extent from two neighbouring offsets and stores it in `PlcRecord.size`; nothing computes an extent. Backwards offsets or an end past the image refuse (exit 3), and a size that is not a multiple of `0x20` warns (`record.size_not_multiple_of_32`). |
| Extent identity `0x80 + n₇₄·0x20 (+0x20 when flag₇₈ ≠ 0)` — lint only; the table wins on mismatch | Data-verified 108/108 records in the enumerated dumps, plus every re-read `plane_a` record; code-consistent | §3.10.1 | `PlcRecord.derived_size()` computes the rule and `_lint_record()` compares it with the stored size (`record.size_disagrees_with_fields`). The stored size always wins, and a `.size` key appears in JSON only when the two differ. If an edit leaves the fields not fitting that size, `PlcRecord.to_bytes()` refuses and prints both numbers instead of re-laying-out the record. |
| Fixed field block: position `+0x40/+0x44/+0x48`, quaternion `+0x50…+0x5C`, vector group `+0x60/+0x64/+0x68`, int32s `+0x70/+0x74/+0x78` | Confirmed — data + consumed by the loader | §3.6, §3.7, §3.10 | `_parse_structured_record()` reads all of them as little-endian float32/int32 and keeps the bytes; `Quat4` stores four separate components, so nothing treats `+0x58` as a 64-bit value and rounding residuals survive because no byte is rewritten. `+0x6C` and `+0x7C` are carried under `unknown_0xNN` names with no decoded view offered. |
| String run: `n₇₄` slots of 32 bytes from `+0x80`, plus one extra slot when `flag₇₈ ≠ 0`; copy each slot as a whole block, padding included | Code-verified + data | §3.10 | `_parse_structured_record()` reads that many slots when the value is greater than zero, plus one more when the flag at `+0x78` is non-zero. One deliberate difference from the loader: it stops at the end of the record instead of reading past it, and warns (`record.slot_run_overruns_record`). Values never seen in samples still parse, each with its own warning. |
| Key is the whole packed string at `+0x00` — no prefix, colon or NUL-aware parsing; matching is strict and case-sensitive | Code-verified for the routine examined (registry identity pending); colons inside shipped keys seen in data | §3.8 | `_lint_file()` groups duplicate keys on the raw 32 bytes of `Slot`, so two keys differing only in padding count as different, and nothing splits on `:`. The tool never resolves tags itself — matching behaviour stays a report claim, not tool behaviour. |
| Per-area scoping: one `.plc` per area folder, no cross-area fallback, extra records are normal, record order means nothing while keys are unique | Resolved — data + code-side corroboration | §2, §3.8 | `PlcFile.from_json()` keeps the record list in authoring order and never sorts, merges or removes entries; duplicate keys are kept and reported with their indices (`tag.duplicate_key`). Each entry is treated on its own. |


The rules above plus §5 are what a converter needs for read → JSON → byte-exact write. §0.1.2 lists the gaps still open in `ae3plc`.


#### 0.1.2 Todo — workable now, not yet in the converter


| # | Item | Description |
|---|---|---|
| 1 | **Handle `count ≤ 0` on purpose** | A zero count already parses and writes back byte-for-byte but says nothing; any unsigned value ≥ 2^31 exits 3 with a message that reads as if the format forbids it. §5's rule is warn, do not reject: accept and warn where `count + 1` entries still fit inside the image, and refuse only when they cannot — naming the layout limit, not the format. *Grounded in the §5 safety row and §3.10 (code-verified); never seen in samples (§6.1).* |
| 2 | **Fix the decode-only `header.count` escape** | JSON gets a `data.header.count` key when the stored count differs from the number of records, but encode then refuses that same document — unlike `header_pad_hex`, which round-trips. Either rebuild the offset table from a raw copy when the two disagree, or refuse at decode as well; both are schema decisions and need no new format facts. *Grounded in §3.1 (count equals record count in 4/4 samples) and the rule that the offset table is authoritative.* |
| 3 | **Warn about `_origin` collisions** | The engine inserts a synthetic `_origin` entry before any real one, so under first-wins an authored record with that key sits behind it and never resolves. Add a warning-only lint that states this in one line; do not reorder or rename anything. The precautionary `<something>_spawn_tag` shape from §6.9 may be included, clearly marked as unproven. *Grounded in §6.8 (code-verified); conditional on registry identity (§6.6), which the warning text must carry.* |
| 4 | **Warn when `player_default` is absent** | The C-side fallback resolves to the literal `"player_default"` (§6.9), which names a record expected in every `.plc` (§2); its absence is not representable in shipped data. Warning-only lint — do not synthesise the record. Inverse of item 3, and unrelated to `_origin`. *Code-supported for the fallback literal; operator-observed for universal presence, not data-verified per sample.* |


### 0.2 Outstanding work


| # | Item | What is still unknown | Closes via | Blocks |
|---|---|---|---|---|
| 1 | **Registry identity** (§6.6) | Whether the hash table `FUN_0036d610` writes is the one a Lua `tag_name` lookup reads; wrapper arguments are untracked and miss sentinels differ per wrapper | Step 2 | Runtime edit advice only (rename, duplicate order, `_origin` collision). Not parsing or round-tripping. |
| 2 | **Provenance of the walked buffer** (§6.7) | Whether `param_2` in `FUN_00518aa8` is the raw file image; plus whether `entry+0x08` vs `entry+0x0C` is one descriptor type or two | Step 3 | Underwrites every code-side claim (§3.10, §3.10.3). Settles format-level endianness (§6.3) if the load path is pinned. |
| 3 | **Downstream field semantics** (`FUN_00518e94`, §4) | Meaning of `unknown_+0x70` and the `+0x60…+0x6C` group only; all offsets are located and their byte ranges known | Step 4 | Editing those fields safely. Parsing is unaffected — preserve raw per §5. |
| 4 | **Name padding past the NUL + length boundary** (`FUN_0035ab88`, §6.2) | How bytes beyond the NUL are filled on both sides, and what a writer does with more than 32 characters (no storage exists for them). The exactly-32 unterminated case is data-verified (§3.3) | **Step 1** | Byte-exactness for hand-written or length-changed names; sets the §5 padding rule. |
| 5 | **`castle_f` `+0x60…+0x6C` enumeration** (§4) | The remaining per-record values in that sample — the only field group not enumerated for a re-read dump | Step 5 | Nothing structural; closes an evidence gap. |


---


## 1. Dump Reference, Provenance & Byte Accounting


| Sample | count | File size | Header bytes | Record bytes | Sentinel offset | First record | Pad after table | Notes |
|---|---|---|---|---|---|---|---|---|
| `travel_b` | 40 (`0x28`) | **5360** | 176 (`0xB0`) | 5184 (`0x1440`) | `0x14F0` ✔ | `0xB0` | 8 B | Byte-verified (§3.1). Source of the terminal empty-`name1` run (§3.4) and its single non-minimal record (`icon:g_chip`, #31). Re-read record-by-record for extents and payload scalars. |
| `snowfesta_f` | 33 (`0x21`) | **4496** | 144 (`0x90`) | 4352 (`0x1100`) | `0x1190` ✔ | `0x90` | 4 B | Source of an empty-`name1` run (§3.4) and the second duplicate-key sample (§6.5). Examined record-by-record in an earlier pass; not re-read since. |
| `castle_f` | 35 (`0x23`) | **6016** | 160 (`0xA0`) | 5856 (`0x16E0`) | `0x1780` ✔ | `0xA0` | 12 B | Source of the non-minimal-extent reference set (§3.5), a mid-file eight-record empty-`name1` run (§3.4) and three byte-identical `icon:g_chip` records (§6.5). Re-read record-by-record for extents and payload scalars. |
| `plane_a` | **328** (`0x148`) | 44432 per sentinel | 1328 (`0x530`) | 43104 (`0xA860`) | `0xAD90` — supplied bytes run flush against it | `0x530` | 8 B | **Largest sample by far**; header and full offset table re-read. Source of the longest observed name (a slot filled to all 32 bytes, no NUL — §3.3), colons inside key slots (§3.8) and a duplicate key with divergent payload (§6.5). Eight records re-read spanning every extent class present; not enumerated. |


**Byte accounting:** header + record bytes = file size exactly for the three enumerated dumps, with no gaps or trailer. For `plane_a` the same arithmetic holds up to the supplied bytes (`offsets[327] = 0xad10`, `offsets[328] = 0xad90`; that last record's counts `(1, 0, 0)` predict a 0x80 extent ending exactly at the marker), so "filesize == sentinel" is consistent there rather than independently hashed. The offset table is the complete and authoritative record index in every case. Per-sample extent distributions: §3.5; per-record size-rule checks: §3.10.1.


**Provenance facts:**
- **All supplied dumps are complete.** Nothing is truncated, and no record lacks a payload block — strings that can look like stray record headers are trailing slots of the preceding record (§3.5), explained by `+0x74`/`+0x78` (§3.10).
- Region provenance (`us`, `uk`, `uk2`, `jp`) is irrelevant to format analysis and need not be recorded; regions differ in content only, never structure.
- All four samples agree on header shape, little-endian u32 encoding, 32-byte name slots and 0x20-quantized extents; `plane_a` validates them at count 328 vs ≤40 elsewhere.


---


## 2. Context & Goal


- **Target:** `.plc` files used by Ape Escape 3 stage areas.
- **Goal:** Convert to JSON for manual editing, then rebuild byte-exact (or semantically correct) binaries.
- **File naming/location:** all named `placeholder.plc`, at `debug/[region]/stage/[area_name]/placeholder.plc`; each stage has several area folders.
- **Sibling files:** `.luc` (compiled Lua), `.pck`, `.eff`, `monkeydb.xml`, `actionseq.asq`, `nav_enemy.nav`.
- **Asset gathering (code-side).** `FUN_0022d7b4` gathers assets per area through a wildcard lookup, then retrieves them by extension-less stem — `placeholder`, `navigation`, `actionseq`, `monkeydb`, and conditionally `monkeytext` / `monkeytext_%s`. *Grade: code-supported for the naming/scoping observation only*; nothing here shows what those lookups return (§6.7).
- **Script fetch is by area name plus extension** (`FUN_002559a0`, extension literal `"luc"` via `FUN_00203f9c`). *Grade: code-supported for per-area scoping only*; it says nothing about how `.plc` files are loaded.
- **Call-graph proximity.** `FUN_0022d7b4` and `FUN_00204154` are called directly from one orchestration function, `FUN_004ddfa4`. *Grade: medium — proximity only.* This does not prove `.plc` provenance (§3.10.3).
- **Per-area scoping.** Each area folder holds exactly one `.plc` describing only its own area: no global registry, shared pool or cross-area fallback; transitions unload the previous area wholesale. Consequences: a converter may treat each file as self-contained; a dangling reference is meaningful only inside its own area; no record can be "inherited" from a neighbouring area (§3.8).
- **Format model (firm):** a `.plc` is a **named anchor / entity-template registry for one area** (§3.8); each record is a 32-byte-slot structure keyed by a string tag, and Lua spawns entities against those tags at runtime.
- **Code-side model:** `FUN_00518aa8` walks the offset table, parses `+0x00` as the key, consumes the fixed field block (`+0x40…+0x78`), reads a self-describing run of string slots from `+0x80`, and inserts the record into a hash structure keyed by that string (§3.10).
- **Known semantics:** `player_default` is a manually authored record present in every `.plc`, serving as the default player spawn point for a stage; a transition may forward a different spawn string for the next area, otherwise the default applies again (*operator-observed for universal presence; code-supported for the C-side `"player_default"` fallback literal*, §6.9). Transitions carry `next_area_name` (an area folder identifier) and `next_spawn_name` (a spawn anchor present in the destination `.plc`), both fetched by the `ChangeArea` class branch in `FUN_0021498c` (*operator-observed for the two value types; code-side correlate for the property names*). Whether a forwarded name exists in the destination area is engine behaviour left to author error; nothing here cross-checks files. Other transition anchors (`seek_AtoB`, `load_trans_*`) are referenced from Lua. Item-identifier strings (`chip1`, `energy`, `life`…) name collectibles and their value, stored as string-slot content inside the record that yields them — never at `+0x00`/`+0x20` (§3.5, §3.9).


> **Scope guard.** Tracking *which string appears in which file* is gameplay territory, not format territory. A string appearing in `.luc` but not the `.plc` is **not** a defect; a string in both files is **not** evidence of a shared role. String-set diffs against `.luc` are used only as background for §3.8 — specifically to show that unreferenced records are normal — never as a source of format findings.
>
> **Negative results (kept so they are not re-imported):** the two 16-byte name fields compared in `FUN_001e11e8` at type-object offsets `+0x10`/`+0x20` are **not** a second instance of the `.plc` dual-name layout (widths 16 vs 32 and base offsets both differ); and runtime writes of `1.0` to `+0x4C`, `+0x50`, `+0x5C` happen in an entity-definition slot that is **not backed by the file** (handle at `+0x30`, type id at `+0x00`), so they are evidence about neither `unknown_+0x4C` (§4) nor the quaternion group (§3.7).


---


## 3. Confirmed Findings (High Confidence)


### 3.1 Header: `u32 count`, then `count + 1` u32 LE offsets, last = EOF sentinel


| Area | count | table entries | table end | first record | header pad |
|---|---|---|---|---|---|
| `travel_b` | 40 (`0x28`) | 41 | `0xA8` | `0xB0` | 8 B |
| `snowfesta_f` | 33 (`0x21`) | 34 | `0x8C` | `0x90` | 4 B |
| `castle_f` | 35 (`0x23`) | 36 | `0x94` | `0xA0` | 12 B |
| `plane_a` | **328** (`0x148`) | **329** | `0x528` | `0x530` | 8 B |


The last table entry equals the file size in every enumerated sample. In `plane_a` the supplied bytes end exactly at `0xad90`. The marker is a size value, not a record descriptor: the loader loops `i = 0 .. count-1` and never processes it (§3.10).


**Code-side reconfirmation.** `FUN_00518aa8` reads a count at `+0` and offsets at stride 4 from `base + 4`, covering exactly `count + 1` entries — the same shape. It says nothing about which buffer those bytes come from (§6.7).


**Scale reconfirmation.** Two independent readings agree on `plane_a`'s count of 328: the field at `+0`, and the table span (`329 × 4 = 0x524` bytes from `+0x04`, ending at `0x528`, then 8 zero bytes to the first record at `0x530`). *Data-verified.*


### 3.2 Header padding: zero-pad to a 16-byte boundary


The gap between the end of the offset table and the first record is exactly the number of zero bytes needed to reach the next 16-byte boundary (8 B, 4 B, 12 B in the three enumerated dumps; 8 B in `plane_a`). This padding is structural — a conforming writer must reproduce it. **Confirmed across four samples.**


### 3.3 Name encoding: fixed 32-byte zero-padded ASCII, terminator optional at full width


```
+0x00: char[32]  name0   ← the tag / lookup key (§3.8)
+0x20: char[32]  name1   ← role unknown; may be empty (§3.4); never read by FUN_00518aa8 (§3.10)
```


- Not length-prefixed and not a plain C string: the field is always 32 bytes and **its size never depends on the text**. A longer name costs no extra bytes and changes nothing in the offset table or extent arithmetic (§3.5).
- ASCII, zero-filled to the full width wherever the text stops early (checked across all 66 name slots of `snowfesta_f`).
- **A slot can be completely full.** Three `plane_a` records hold `"ph_trap_pla_a_warpcam_range_pla_"` — exactly 32 characters filling `+0x00…+0x1F`, with no NUL anywhere inside the field. In all three, `name1` is empty and `+0x70 = 1`. Re-read at record bases `0x4810`, `0x6d90`, `0xa1f0`; each has table extent `0x80` with `n₇₄ = flag₇₈ = 0`, so a full-width name does not change layout. *Data-verified (3 instances, one sample).*
- **Longest observed name: 32 characters** (`plane_a`). No supplied record has a name longer than the field can hold.


**Reader/writer rule.** Text ends at the first NUL or at byte 31, whichever comes first; there is no terminator to save beyond the field itself. Code that reads these slots as plain C strings will mishandle the full-width case, and any writer must be able to emit a slot with no terminator (§5).


> **Truncation shape — inferred.** `plane_a` also holds the unprefixed tag `warpcam_range_pla_a`, plus many tags built as `<prefix>` + an existing base tag. Joining that prefix onto this base would need 33 bytes; what is stored is exactly its first 32 characters, and every other joined tag fits in 31 characters plus NUL. This looks like a writer that cuts at the slot width and writes no terminator, but it rests on one instance plus a naming pattern — nothing observed shows the cut happening (§6.2). The unprefixed record and its full-width twin are byte-identical across their whole `0x80` extent except for the two name slots (*byte comparison data-verified; the truncation reading is inferred*).


### 3.4 Two name slots per record — but the second may be empty


| Sample | count | records | run position |
|---|---|---|---|
| `castle_f` | 8 of 35 | indices 12–19 (`seek_FtoE`, `load_FtoE`, `zako_range1_toy_e`, `door_range1`, `vol_must_die`, `touch_e00_00`, `touch_e02_00/01`) | mid-file, single run |
| `snowfesta_f` | 4 of 33 | R20–R23 (`seek_FtoD`, `load_FtoD`, `snow`, `no_snow`) | mid-file, single run |
| `travel_b` | 8 of 40 | R32–R39 (`load_BtoA`, `seek_BtoA`, `range_*`, `camparam_01`) | terminal, single run |
| `plane_a` | not enumerated | several stretches; the one starting at `seek_AtoC` is long and holds all three full-width-name records | mid- and late-file, **multiple runs** |


- Empties **cluster**; they do not scatter. Contiguity holds on every re-read `plane_a` record.
- Where `name1` is populated it has always equalled `name0`; no counterexample in any sample.
- The run's *position* and tail members vary everywhere, so match on contiguity, never on index. **One run per file is not a rule:** `plane_a` puts populated records between stretches (an empty-`name1` camera record at `0x52b0` is immediately followed by a populated `ph_trap_pla_a_player_a1` at `0x5330`). *Subset-verified.*


**Evidence status for `name1`:** it has never been seen holding a value that differs from `name0`, and the only direct evidence that `+0x20` is a real second field is the empty runs. The "display/alias name" hypothesis is ruled out (§3.8), `FUN_00518aa8` never reads `+0x20`, and no engine-side structure offers a replacement role (§2 negative results) — candidate roles removed without replacement. It could still be consumed by entity initialisation, or be redundant authoring metadata. The two properties are independent: an empty-`name1` record can still carry string slots (`castle_f` #16 `vol_must_die`, and both `plane_a` instances, have no `name1` but one slot, `fall`). **Role of `name1`: unproven.** The strongest correlate is `+0x70` (§4); *scope: four samples, other areas untested.*


### 3.5 Record extents are quantized to 0x20 (32-byte slots)


Every record extent seen is a multiple of 32; records carry a variable number of trailing 32-byte slots counted by `+0x74` plus an optional flag-driven extra slot (`+0x78`).


| Sample | 0x80 | 0xA0 | 0xC0 | 0xE0 | total records |
|---|---|---|---|---|---|
| `castle_f` | 19 | 1 | 3 | 12 | 35 |
| `snowfesta_f` | 30 | 2 | 1 | 0 | 33 |
| `travel_b` | **39** | **0** | **1** | **0** | **40** |


The smallest extent seen anywhere is **0x80**, which matches exactly the fixed field block the loader consumes. No record consists of name slots alone. Extent distributions differ strongly by area (`travel_b` has no 0xA0 or 0xE0 extents), so per-sample histograms are not interchangeable (§6.1).


**`plane_a` (partial):** re-confirms 0x80 as the floor and attests the 0xA0/0xC0 classes; not enumerated. Its record region (43104 B) exceeds the all-minimal floor for 328 records by **exactly 1120 bytes = 35 slots of 0x20**, which is what the size rule predicts in total — a consistency check, not per-record proof.


**Records with a non-minimal extent:**


| Sample | idx / base | name@+0x00 | trailing string slots | `n₇₄` / `flag₇₈` | size |
|---|---|---|---|---|---|
| `castle_f` | #11, #21, #34 | `icon:g_chip` | `chip1`, `icon` | 1 / 2 ✔ | 0xC0 ×3 |
| `castle_f` | #16 | `vol_must_die` (empty `name1`) | `fall` | 1 / 0 ✔ | 0xA0 |
| `castle_f` | #22–#33 | `enemy_generator0…11` | `enemyspawn`, `TRAP_NAME enemy_generatorN`, `GEN_PARAM toyhouse_e` | 3 / 0 ✔ | 0xE0 ×12 |
| `snowfesta_f` | R19 / R30 / R32 | `icon:g_chip` ×2, `enemy_pow01` | `chip1`+`icon`; `chip1`; `zak_pow_nrm` | 1/2, 1/0, 1/0 ✔ (earlier pass) | 0xC0, 0xA0, 0xA0 |
| `travel_b` | R31 | `icon:g_chip` | `chip1`, `icon` | 1 / 2 ✔ | 0xC0 |
| `plane_a` | `0x4590` | `ph_trap_pla_a:icon:g_chip` | `chip1`, `icon` | 1 / 2 ✔ (re-read) | 0xC0 |
| `plane_a` | `0x21F0` | `vol_must_die` (empty `name1`) | `fall` | 1 / 0 ✔ (re-read) | 0xA0 |


- **Trailing slots hold literal strings that are not tags and have no internal structure** (`fall`, `enemyspawn`, `TRAP_NAME enemy_generatorN`, `GEN_PARAM toyhouse_e`, `zak_pow_nrm`), consistent with the exact-match model (§3.8) and with the loader reading them as plain byte strings (§3.10). Item-identifier vocabulary appears here too — `chip1`, `icon`, `chip10`, `energy`, `life` — and never at `+0x00`/`+0x20` (§3.9). Note that `snowfesta_f` R32's `zak_pow_nrm` is a *slot*, not a record (`offsets[32] = 0x10F0`, `offsets[33] = 0x1190`).
- **Layout identity:** the two-slot chip records (`castle_f` #11/#21/#34, `travel_b` R31) are **byte-identical across their whole 0xC0 extent** — same names, position bytes `E9 31 52 42 D0 B9 15 40`, identity quaternion, `(2.0, 2.0, 1.5, 1.0)` at `+0x60…+0x6C`, counts `(0, 1, 2, 0)`. *Data-verified on the two dumps read record-by-record; `snowfesta_f` R19 shares the layout from an earlier pass and was not re-read.* The same payload appears in `plane_a` under colon-bearing tags (§3.8).


### 3.6 Payload `+0x40 / +0x44 / +0x48` = position (x, y, z)


Coherent world-space triples, read explicitly by `FUN_00518aa8`; **layout confirmed** and safe to edit (§5). Records re-read in `plane_a` decode to the same kind of coherent triples.


### 3.7 Payload `+0x50 … +0x5C` = unit quaternion (x, y, z, w)


Norm² ≈ 1.000 wherever a rotation is present; most trigger records hold identity `(0,0,0,1)`; all four floats are read explicitly by the loader.


**Residuals land in near-zero components, not in a separate field.** Where a component should be zero it is stored as a tiny rounding residual instead — for example bytes `00 30 8D 24` (≈6e-17) at **+0x5C** with **+0x58 exactly zero**, reproduced verbatim in two re-read `plane_a` records (`player_default` @`0x18b0`, `revive_a00` @`0xd30`). No record in any supplied dump has a residual-sized value at `+0x58`; nonzero values there are ordinary z components. **So there is no separate field and no 64-bit span at `+0x58`.** Keep the residual bytes if you need byte-exact output. *Data-verified for `castle_f`, `travel_b` (re-read per record) and two `plane_a` records; carried from the earlier `snowfesta_f` pass otherwise.* Runtime writes of `1.0` near these offsets in a non-file-backed slot are not evidence about this group (§2 negative result).


Zero never occurs in any sample — treat an all-zero quaternion as unset only as defensive advice for hand-written files.


### 3.8 Resolution model: strict string match, silent miss
*(source: user observation of `.luc` files; matching and miss behaviour corroborated code-side by `FUN_0036d6f4`)*


- **Key = the whole packed 32-byte slot at `+0x00` (`name0`).** No prefix, colon or namespace parsing, and no NUL-aware splitting. Matching is strict and case-sensitive over all 32 bytes: the lookup routine compares both 16-byte halves of the packed name with SIMD equality and requires every bit to match in both results. *Code-verified for `FUN_0036d6f4`; whether that routine serves `.plc` tag lookups depends on registry identity (§6.6).*
- **Colons are ordinary content.** Three `plane_a` records carry `name0 = "ph_trap_pla_a:icon:g_chip"` (bases `0x4590`, `0x6b10`, `0xa030`) next to plain `icon:g_chip` records with identical payload bytes; nothing splits on the colon on either side of the examined path. *Data-verified for slot content; resolution behaviour conditional on §6.6.*
- **A miss is silent.** A key that matches no record does not crash, error or stop the area — the entity simply does not spawn (`FUN_0036d6f4` returns null with no error, log or fallback). Renames therefore fail without any signal (§5). Because failure is silent, duplicate resolution must be deterministic: append-on-insert plus first-match gives **lowest index wins** (§6.5), conditional on registry identity (§6.6).
- **Record order is authoring order** (no sample is sorted alphabetically); it means nothing while keys are unique and decides everything when they repeat (§3.10.2).
- Extra records are normal: a `.plc` can hold many more records than anything references — an expected property, not a defect (in `snowfesta_f`, 9 of 32 unique tags never appear in that area's `area.luc`).
- **The key is `name0`, not `name1`:** the empty-`name1` runs are exactly the transition anchors Lua must spawn, and the loader parses one string per record from `+0x00`. *Code-supported, cross-area.*


Converter guidance for renaming, reordering, deleting, adding and duplicating is in §5.


### 3.9 Item-identifier strings (stub)


Identifier vocabulary (`chip1`, `chip5`, `chip10`, `chip100`, `energy`, `life`, … — numeric suffix = amount) names collectibles and their value; the suffix semantics is **unproven** but immaterial. Inside a record these occupy the string run at `+0x80` (`chip1` as element 0 of the run counted by `+0x74`; `icon` as the extra slot admitted by `flag₇₈`) and are structurally indistinguishable from `fall` or `enemyspawn`. **They never appear at `+0x00`/`+0x20`.**


### 3.10 Code-side evidence: record walk and tag registry


`FUN_00518aa8` walks a record array driven by an offset table and registers each record in a hash structure keyed by its name string — the strongest on-goal function found, because the offsets it consumes match this report's layout point for point. *Provenance caveat: §3.10.3.*


- Reads `count = *param_2`; computes an end value (`base + count*4 + 8`) into its iterator structure but **never reads that field back** — the loop bound is a count comparison re-evaluated from memory each pass, so no limit of any kind bounds the walk.
- Loops `i = 0 .. count-1` under a positive-count guard: zero or negative skips all record processing (§5). The EOF marker is never processed (§3.1).
- Record pointer = `base + offsets[i]`, offset *i* read at stride 4 from `*(int*)(X + i*4 + 4)`.
- Per record it parses a byte string from `+0x00` (`FUN_0035ab88`) and consumes floats `+0x40/+0x44/+0x48` and `+0x4C`, the quaternion `+0x50…+0x5C`, three floats `+0x60/+0x64/+0x68`, and int32s `+0x70`, `+0x74`, `+0x78` — the last three passed as trailing arguments to `FUN_00518e94`.
- **String sub-array:** if `*(rec+0x74) > 0`, it reads that many 32-byte strings from `rec+0x80` at stride `0x20`; then, if `*(rec+0x78) != 0`, one more slot immediately after the run. Slots are copied into runtime storage as **whole 32-byte blocks**, padding included (*code-verified*; this is what makes byte-exact round-tripping possible, §5).
- It registers each record through a hash insert (`FUN_0036d610`) with `(table, name_from_+0x00, entity)`; the sibling lookup `FUN_0036d6f4` searches the same structure (§3.10.2). Before the loop it creates and registers a synthetic entry under the literal key `"_origin"` (§6.8).


**Offsets read vs. not read (code-verified).** Consumed: `+0x00`, `+0x40…+0x4C`, `+0x50…+0x5C`, `+0x60/+0x64/+0x68`, `+0x70/+0x74/+0x78`, and the `+0x80` run. **Never read: `+0x20` (`name1`), `+0x6C`, `+0x7C`.** Because this path never reads `+0x20`, any claim that `name1` drives `+0x70` (§4) is untestable from it rather than eliminated.


**No validation anywhere (code-verified, scope-limited).** Nothing checks the string count or extra flag against record extent, iterator end, or any other bound — and no limit is even available to be ignored, since the end field is dead code. The loop runs unconditionally for the stated count plus one optional slot; **a bad `+0x74` over-reads silently rather than erroring.** *Scope:* this settles bounds-checking *for `FUN_00518aa8` only*; another load path would be unaffected, and §6.7 means we cannot yet confirm this path loads `.plc` files at all. No supplied record breaks the size rule (§3.10.1), so there is no data instance to test against; a bad record — should one exist in an unexamined build — would be over-read rather than rejected or skipped, and whether that gives garbage, a crash or harmless slack is **undetermined**.


**Two structural consequences.** `+0x78` is read as *truthiness*, not a count: every nonzero value seen across the samples is exactly `2` (all three `castle_f` chip records, `snowfesta_f` R19, both colon-bearing chip tags in `plane_a`), and each still yields exactly one extra slot. And the minimum extent 0x80 is explained mechanically — two name slots plus exactly the fixed field block this function reads (§3.5); everything past `+0x80` is string payload.


**Pointer arithmetic matches a raw header.** Offsets read at `base + i*4 + 4`, end value `base + count*4 + 8`: the shape covered is "count field at +0, then `count+1` u32 offsets" — that is, `param_2` sitting on the first byte of a `.plc`. Only the stride-4 reads matter here (the end value is never consulted). This raises confidence that the walked buffer is the raw file image; nothing proves it (§6.7).


#### 3.10.1 Data verification against the supplied dumps


The rule implied by the code — **`extent == 0x80 + n₇₄·0x20`, plus `0x20` when `flag₇₈ ≠ 0`** — holds for every record in all three enumerated samples: **108/108**.


| Sample | records | conforming | `n₇₄` values seen | `flag₇₈` values seen |
|---|---|---|---|---|
| `snowfesta_f` | 33 | **33** | 0, 1 | 0, 2 |
| `travel_b` | 40 | **40** | 0, 1 | 0, 2 |
| `castle_f` | 35 | **35** | 0, 1, 3 | 0, 2 |


Both re-read dumps also re-confirm §3.1 end to end (counts `0x28`/`0x23`, table ends `0xA8`/`0x94`, sentinels equal file size, 8 B / 12 B zero pad). Every record ending on a non-0x80 boundary places its last string slot flush against the next offset-table entry. All eight re-read `plane_a` records conform; that sample was **not** enumerated, so 108/108 stays scoped to the three dumps and §3.5's aggregate arithmetic is the only whole-file check available for it.


**Untested combinations:** `n₇₄ = 0` with a nonzero flag, `n₇₄ > 3`, and any `flag₇₈` value other than 0 or 2 appear nowhere in the supplied data (§6.1).


#### 3.10.2 Registry structure


- Insert appends to a bucket chain tail and never overwrites or dedups (*code-verified*); lookup stops at the first exact match, so order does not matter for unique keys but with duplicate keys insertion order — equal to record-table order — decides: **lowest index wins**. Conditional on registry identity (§6.6).
- A miss returns null with no error, log or fallback path (*code-verified*; behaviour described in §3.8).
- **Converter note:** record slots and hash nodes come from separate pools; their lifetimes must not be conflated.


#### 3.10.3 Provenance caveats


1. **`param_2` was never pinned to the raw `.plc` buffer.** Treat every code-side conclusion as *code-supported for this layout*, not *proven for the file* (§6.7).
2. **Ghidra variable tracking is incomplete here** (`in_t5_udw`, `in_register_000000fc` undefined), so base-pointer arithmetic may be slightly off; the semantic pattern — count, stride-4 offsets, `base + offset[i]` — is unambiguous.
3. **Registry identity is assumed, not shown** (§6.6); call-graph proximity narrows nothing.


---


## 4. Unknown Fields (marked per stop-loss rule)


> Runtime writes of `1.0` to `+0x4C`, `+0x50`, `+0x5C` happen in an entity-definition slot that is **not backed by the file** (§2 negative result). They are not evidence about `unknown_+0x4C` or the quaternion group and must not be read as supporting either. No dump data underlies any entry below; per-sample attributions stand exactly as recorded.


| Sample | Field-level examination available | Basis |
|---|---|---|
| `castle_f` | Extents, slot counts/flags, `+0x4C`, `+0x58`, `+0x70`, `+0x74`, `+0x78`, `+0x7C` re-read per record; `+0x60…+0x6C` **not** enumerated | supplied dump (35 records) |
| `travel_b` | Extents, slot counts/flags, `+0x4C`, `+0x58`, `+0x60…+0x6C`, `+0x70`, `+0x74`, `+0x78`, `+0x7C` re-read per record | supplied dump (40 records) |
| `snowfesta_f` | All fields verified per record in an earlier pass; not re-checked since — treat with most care where so marked | supplied dump (33 records) |
| `plane_a` | Header and full offset table re-read; for eight records spanning every extent class present: extents, slot counts/flags, `+0x4C`, `+0x58`, `+0x60…+0x6C`, `+0x70`, `+0x7C`. **Not enumerated** | supplied dump (328 records) |


| Offset | Observed | Consumed by `FUN_00518aa8`? | Verdict |
|---|---|---|---|
| `+0x20` (`name1`) | Always equal to `+0x00` where populated; empty in clustered stretches (§3.4) | **Never read** | Role unproven — preserve raw (§5). |
| `unknown_+0x4C` (float) | 1.0 in all 108 enumerated records, no exception (`castle_f`, `travel_b` re-read per record; `snowfesta_f` earlier pass); spot-checked on eight `plane_a` records including all three full-width-name records, no counterexample | Read and passed onward — consumed data, not trailing padding | Meaning unproven (uniform scale vs always-1 sentinel) — preserve raw. |
| `unknown_+0x60/+0x64/+0x68` (3 floats) | Vary by record family in all four samples: identity-style (1,1,1), chip signature (2.0, 2.0, 1.5), repeated byte-identical triples (`haiti_a_tra_b_poster_*`, `range_*`), and large transition triples on `seek_*` / `camparam_*` | Consumed | Scale-vs-range unproven; the transition triples argue against a plain scale factor — preserve raw. |
| `unknown_+0x6C` (float) | W = 1.0 in every record of all samples examined (`castle_f`, `travel_b` re-read; `snowfesta_f` earlier pass; spot-checked eight `plane_a`) | **Never read** | Meaning unproven — preserve raw. The per-record value lists are not repeated here; `castle_f`'s values are still unenumerated (§7, step 5). |
| `unknown_+0x70` (int32) | 1 exactly on the empty-`name1` records and 0 elsewhere, in all four samples (see correlation below) | Consumed; stored to runtime slot +0x50 and **never branched on** anywhere in the assessed path (*code-verified for storage only*) | Meaning unproven — preserve raw. |
| `unknown_+0x7C` | Reads 0 in every enumerated record (`castle_f`, `travel_b` re-read per record); spot-checked eight `plane_a` records; no nonzero instance anywhere in supplied data | **Never read** | Meaning unproven — preserve raw. |


> **Stated observation:** `+0x70 == 1` ⟺ `name1` empty holds in all four samples — re-checked per record on `castle_f` and `travel_b`, subset-rechecked in both directions on `plane_a` (no violation among the records read), carried from the earlier pass for `snowfesta_f`. *Scope:* established over these four samples; other areas untested. Causality is not claimed, and no examined code path tests it (§3.10).


**Unattributed offsets:** none outstanding. The former `+0x58` entry is resolved into §3.7 — residual-sized bytes read at `+0x5C`, and every nonzero value at `+0x58` is an ordinary quaternion-z component.


---


## 5. Recommended Parser Contract


```
u32 count                          // 0 or negative is legal but degenerate: no records processed (§3.10)
u32 offsets[count + 1]            // offsets[count] == filesize  (EOF sentinel; NOT a record — §3.1)
zero-pad to 16-byte boundary
for i in 0 .. count-1:            // loader bound is `count` (§3.10)
    extent = offsets[i+1] - offsets[i]     // ALWAYS a multiple of 0x20 — take from table, never infer (§6.1)
    name0  = slot32(+0x00)                 // TAG / LOOKUP KEY. Fixed-width field per §3.3; matched strictly over
                                           //   all 32 packed bytes and never split on ':' or anything else (§3.8).
    name1  = slot32(+0x20)                 // may be empty; correlates with +0x70 (§4); never read by the loader (§3.10)
    pos    = float3[3]      @ +0x40         // CONFIRMED (x, y, z)
    f4C    = float          @ +0x4C         // 1.0 in all enumerated records; semantics unproven (§4)
    quat   = float4          @ +0x50         // CONFIRMED (x, y, z, w); near-zero components carry rounding residuals (§3.7)
    vec3?  = float3[3]      @ +0x60/+0x64/+0x68   // read by the loader; +0x6C is not (§4)
    f70    = int32           @ +0x70          // unknown; stored to runtime slot, never branched on (§4)
    n_str  = int32           @ +0x74          // CONFIRMED: number of string slots at +0x80 (§3.10)
    extra  = int32 != 0      @ +0x78          // CONFIRMED: one further slot after the run; observed values are 0 or 2 (§3.10)
    f7C    = raw             @ +0x7C          // not consumed by the code path examined; reads 0 in supplied records (§4)
    strings = [ slot32(+0x80 + k*0x20) for k in 0..n_str-1 ]
            + ([ slot32(+0x80 + n_str*0x20) ] if extra else [])   // §3.10 — copy each slot as a full 32-byte block
    check: extent == 0x80 + n_str*0x20 + (extra ? 0x20 : 0)         // validation only — table wins on mismatch; the loader itself checks nothing (§3.10, §6.1)


slot32(off): read bytes [off .. off+31] verbatim; decode as ASCII up to the first NUL, or all 32 bytes if none occurs
            (§3.3). Name length never affects extent, slot count or table arithmetic.
```


### Converter safety rules


| Operation | Safety |
|---|---|
| Edit `name0` in place, same byte length | **Byte-exact.** Safe. |
| Change `name0` *length* | Requires rebuilding the offset table and re-padding the header to 16 B, **and updating every `tag_name` reference elsewhere.** A length change cannot alter a record's extent — name slots are fixed width (§3.3) — but it shifts every following offset. |
| Emit a fully occupied 32-byte slot (no NUL) | **Seen in shipped data** (§3.3) and must round-trip byte-for-byte: all 32 bytes verbatim, no terminator appended. Whether the resulting tag resolves at runtime depends on the lookup side producing identical packed bytes (§3.8), conditional on registry identity (§6.6). Today's tool refuses this input instead of writing it (§0.1.2 item 1). |
| Preserve name-slot padding byte-exactly | **WARN — low confidence.** Per §3.8 matching is not NUL-aware and per §3.10 slots are copied verbatim, so any difference between how the file side and the lookup side fill bytes past the NUL breaks resolution silently. Corroborated on the **engine** side only: every packed-name construction observed assembles fixed chunks and explicitly zeroes all remaining slot bytes — `"game_mode"` (`FUN_00236878`); `"player_spawn_tag"` in two independent sites (`FUN_004ddfa4`, `FUN_00203e54`); `"ape_mgs"` (`FUN_004ddfa4`); `"_origin"` (`FUN_0020d514`); `"default"` (`FUN_005e30b4`); Lua-side property defaults packed through `FUN_0035ab88` (`FUN_001bcf30`); and `FUN_0020d70c`'s miss path, which zeroes the whole destination block. None shows how *file* bytes past a NUL were produced, so §6.2 stays open and this warning stands; the magnitude is unmeasured (register population lost in decompilation). Shipped data proves only that a slot may be *fully* occupied (§3.3), not what happens to partially filled ones past the NUL. |
| Rename an anchor | **Silent failure.** No crash; the entity simply stops spawning (§3.8). Must be done together with every referencing file in that area — the most dangerous edit precisely because there is no error signal. Avoid `_origin` as a name: the engine inserts it before any record, so under first-wins an authored `_origin` loses (§6.8; conditional on §6.6). Avoid the `<something>_spawn_tag` shape too: `player_spawn_tag` is a concrete instance the engine both inserts and queries (§6.9), so the precaution is no longer hypothetical, though the convention itself is unproven and collision stays conditional on registry identity (§6.6). If registry identity fails, this advice is void along with the duplicate-key row beside it. |
| Delete a record | **Safe** for game stability; silently removes the entity (§3.8). |
| Reorder records | **Semantically safe** — resolution is by string match, not index (§3.8) — but changes file bytes; the table must be rebuilt and the header re-padded. |
| Add a record | Safe. Extra/orphan records are a normal property of the format (§3.8). |
| Duplicate a name | **Allowed: only the lowest-index copy resolves; later copies are kept but inert** (§3.10.2, §6.5) — conditional on registry identity (§6.6). Literal duplicates already exist in shipped data (`castle_f`, `plane_a`). |
| Emit `count` ≤ 0 | **Warn, do not reject.** Legal but degenerate: the synthetic `_origin` insert happens before the loop guard, so the registry would hold only that key and no record would be processed (§3.10). An implementation may still decline to round-trip such files outright, which is what it does for negative signed counts (§0.1.2 item 2). |
| Edit position / quaternion | Safe; semantics confirmed (§3.6, §3.7). Keep residual bytes if byte-exactness matters. |
| Change `+0x74` or `+0x78` | **Unsafe without recomputing the extent.** Both are structural: they decide how many slots exist and where the record ends (§6.1); see §3.10 for why a wrong value produces no error signal at all. |
| Edit `+0x4C`, `+0x60…+0x68`, `+0x70`, `+0x7C` or any raw byte ≥ `+0x60` | **Unsafe.** Semantics unproven (§4). Note that `+0x60/+0x64/+0x68` *are* consumed by the loader, so garbage there is not inert. |
| Emit a record whose extent ≠ derived size | **Warn, do not silently accept.** Never seen in data — the rule holds for every enumerated and spot-checked record (§3.10.1) — so any hit is new information rather than a known case; see §3.10 for loader behaviour. |


### Recommended converter deliverable: cross-reference report


Because resolution is by strict string match and scoping is per-area (§2), emit **per area**:
- all `name0` tags defined in the `.plc`;
- all tag-shaped strings found in that area's referencing files (`.luc` primarily; also `.eff`, `monkeydb.xml`, `actionseq.asq`, `.pck`);
- **unreferenced tags** — informational surplus, **not** errors (§3.8);
- **dangling references** — candidates, not confirmed defects: the Lua side may legitimately define its own strings (§2 scope guard), and extraction alone cannot attribute a string to the `tag_name` role;
- **duplicate tags**, flagged with which index resolves under first-wins (§6.5);
- **full-width (unterminated) name slots** — listed explicitly, since they are legal in shipped data but currently refused rather than written (§3.3, §0.1.2 item 1);
- **missing `player_default`** — warn if absent, since its absence is not representable in shipped data (§6.9); inverse of, and unrelated to, the `_origin` check (§0.1.2 items 3–4);
- **extent mismatches** against `0x80 + n₇₄·0x20 (+0x20)` — a cheap structural lint; every supplied record passes it, so any hit is new information (§3.10.1, §6.1).


This turns the string-match model into a static check for duplicates and extents (§6.1, §6.5); it cannot settle duplicate *intent*, nor registry identity (§6.6).


---


## 6. Open Questions


1. **Per-field semantics — name and type of every record field.** Listed first as the converter-schema priority: a field cannot be given an adequate JSON name, or a correct type, until its role is known. Located with known byte ranges but unproven (§4): `+0x20` (`name1` — role unproven, §3.4); `+0x4C` (uniform 1.0 — scale vs always-1 sentinel); `+0x60/+0x64/+0x68` (scale vs range; the large transition triples argue against a plain scale factor); `+0x6C` (1.0 everywhere, never read — meaning unproven, and whether it belongs to the `+0x60` group is unsettled); `+0x70` (1 exactly where `name1` is empty, 0 elsewhere; stored, never branched on — meaning unproven, and its schema type, bool vs int, is a decision not yet made); `+0x7C` (reads 0 everywhere, never read). Already named and typed: the two name slots, position `+0x40…+0x48`, quaternion `+0x50…+0x5C`, slot count `+0x74`, extra-slot flag `+0x78` (§3.10). Downstream consumer: `FUN_00518e94`, which takes `+0x70/+0x74/+0x78` as trailing arguments. Parsing is unaffected — §5's preserve-raw rule holds until each field is named — so this gates schema naming and typing, not round-tripping. *Scope: §4's per-sample attributions stand as recorded; registry identity (§6.7) remains the priority for runtime-resolution claims.*

2. **Variable record sizing — verified on every enumerated record; boundaries untested.** The rule holds for **108/108** records across the three enumerated dumps (§3.10.1) and every re-read `plane_a` record, with `n₇₄ ∈ {0, 1, 3}` and `flag₇₈ ∈ {0, 2}`. Open:
    - **Unseen combinations.** `n₇₄ = 0` with a nonzero flag, `n₇₄ > 3`, and any `flag₇₈` value other than 0 or 2 appear nowhere in the supplied data, so behaviour at those boundaries is unknown.
    - **Loader reaction to a violation is undetermined** (no validation of any kind exists — §3.10): garbage, crash or harmless slack must not be asserted either way, and no supplied record exercises the path.


3. **Name field length boundary — narrowed by data, still OPEN.** `FUN_0035ab88` writes only words 0–7 of its destination, so there is **no overflow past the 32-byte block** (*high confidence*). Its two-chunk × ~16 fixed-width integer parse is consistent with `char[32]`, but that is idiom inference rather than proof. Shipped data fixes one end of the range: `plane_a` stores three tags filling all 32 bytes with no NUL (§3.3) — consistency, not proof; no call site producing such a literal has been examined (*inferred*). Remaining unknown: (a) what any writer does with more than 32 characters, for which **no storage exists** inside the field; and (b) how bytes past the NUL are filled file-side versus lookup-side. Per §3.8, silent truncation at the slot width would make a long `tag_name` unresolvable with no error signal. `FUN_0035ab88` is a generic literal-packing helper called with C literals and stack buffers at several sites; those call sites may settle (b). The engine-side zero-fill instances in §5 corroborate the shape but say nothing about *file* bytes. A deductive chain would close this without new dumps — full-equality matching (`FUN_0036d6f4`), 32-byte key copying (`FUN_0036d610`), Lua-side values packed as 32-byte blocks (`FUN_0020d70c`), file-side slots zero-filled per §3.3, and tag matching working in practice — but its load-bearing premise is registry identity (§6.6), so **settling §6.6 would also settle this**. **§7, steps 1–2.**


4. **Endianness confirmation beyond doubt.** PS2 MIPS is little-endian and all evidence supports this — across four samples including a 328-record file whose header arithmetic closes exactly (§3.1) — but no magic or version marker confirms format-level endianness guarantees. It settles incidentally if the load path is pinned (item 7).


5. **Trailing string slots.** Slot count is explicit per-record data at `+0x74`, so presence is authored rather than inferred from entity class or stage content; no further dump is required. What remains is an authoring observation: which families tend to carry slots (chips, generators, trap params) versus none (player spawns, transitions, cameras).


6. **Duplicate keys — mechanism resolved conditionally; intent open.** `icon:g_chip` appears three times in `castle_f` (all byte-identical over their full 0xC0 extent, §3.5) and twice in `snowfesta_f` (R19 = 0xC0 with `chip1`, `icon`; R30 = 0xA0 with `chip1`), neither instance referenced from `area.luc`. `travel_b` is a negative result: 40 records, 40 unique tags. **`plane_a` adds two things:** repeated chip-family tags (`icon:g_chip`; `ph_trap_pla_a:icon:g_chip` ×3 with identical payload bytes), plus the first case of a repeated key whose *transform* fields differ — tag `camparam_02` at bases `0x20f0` and `0xad10` with different z-position bytes (`… 7d 0e ff c2 …` vs `… 7d 0e e7 c2 …`) and entirely different quaternions, otherwise identically shaped (extent 0x80, counts `(1, 0, 0)`, empty `name1`). Re-read from the supplied dump; full duplicate census not performed.


   **Struck as a mechanism:** last-insert-wins — insert appends to the chain tail and never overwrites or dedups, lookup breaks at first match, insertion order equals record-table order, so the **lowest-index duplicate resolves** and later copies are kept but inert (§3.10.2). Four links carry that conclusion: append-not-overwrite, stop-at-first-match, insertion order = table order (all *code-verified*), plus "this registry is the one tag resolution reads" (**unproven**, §6.6).


   **Still open:** whether existing duplicates are deliberate or dead data — byte-identical copies make a copy-paste artefact at least as plausible as intentional multiplicity, though `plane_a`'s divergent `camparam_02` pair shows repeated keys whose copies were edited independently. This decides whether the converter may emit duplicates freely (§5).


7. **Registry identity with the Lua `tag_name` path — still open, highest priority.** The structure is settled: chained hash keyed by the whole packed name, matched insert/lookup pair, node value at `+0x20`, chain link at `+0x24` (*code-verified*). Four advances narrow it without closing it: an **access path** exists (the table is field 0 of an entity-processing-state object via `FUN_00271710` / `FUN_00271764`, consumed by `FUN_003713f8`); there are **at least two independent consumers** beyond the `.plc` insert path (`FUN_00236878`, which packs `"game_mode"` and compares its lookup result to 3, plus a candidate third in `FUN_004ddfa4` whose hash-insert callee is unaddressed), alongside an enumerate-all visitor operation (`FUN_0036d844` / `FUN_0027242c`) whose vtable targets are unexamined; the **miss sentinel depends on the wrapper** (0 via `FUN_003713f8`, −1 via `FUN_0025f14c`/`FUN_0050ed80`), so consumer contracts must be checked one by one; and **one key pair is pinned end to end** — for `player_spawn_tag`, insert (`FUN_004ddfa4`) and lookup (`FUN_00203e54`) derive their table from the same holder `FUN_00271764` (§6.9). Structural constants are not identifying — the resource cache uses another fixed 128-slot table (`FUN_00164dc8`) and the same hash module serves non-string keys (`FUN_0036d20c`). What remains unproven is that the table *instance* `FUN_00518aa8` fills is the one tag resolution reads; the pinned pair says nothing on that point, and nearly every code-side conclusion about resolution — strict matching (§3.8), silent miss, first-wins duplicates (§6.5), `_origin` and spawn-tag collision order (§6.8) — depends on it. Next step: §7, step 2.


8. **Provenance of the walked buffer.** Is `param_2` in `FUN_00518aa8` the raw `placeholder.plc` image, or something transformed between file and record array? The arithmetic matches a raw header exactly (§3.10), so every code-side conclusion is *layout-supported*, not proven for the file; an xref has been located but the register carry is invisible in the decompile (*grade: medium-high on intended linkage*). This affects no parsing or re-emission rule, and it underwrites §3.10.3. Also open: whether `entry+0x08` vs `entry+0x0C` are fields of one descriptor type or two container types (the find functions read different offsets from structurally identical 16-byte entries; a leaning toward `+0x08` exists for the iteration path, *grade: medium*). Next step: §7, step 3.


9. **`"_origin"` reserved key — purpose open.** The walk registers a synthetic entry under the literal key `"_origin"` before processing any record; it has no representation in any `.plc` but occupies namespace. Collision semantics are resolved code-side: inserted first, so under first-wins an authored `_origin` loses — and this holds even when count is zero or negative, since the insert precedes the loop guard (§3.10). *Conditional on registry identity (§6.6).* The authored `player_default` record (§2) is a separate mechanism and is not evidence about this sentinel. What remains open is what the sentinel is **for**. Converter implication: never emit this key (§5), and see §0.1.2 item 3 for the lint that should say so.


10. **Spawn-tag naming convention — handoff resolved, convention still unproven.** `setupArea` receives one options table with a `spawn_tag` field naming a spawn anchor for the player (*operator observation*); the C side resolves the key `player_spawn_tag` and falls back to the literal `"player_default"` when the resolved block is all zero (§6.9 mechanism, §2 semantics). `player_spawn_tag` is demonstrably both inserted and queried engine-side, and is not a record in any supplied `.plc`. What stays unproven is the naming convention itself: whether an authored `.plc` record carrying such a name collides remains conditional on registry identity (§6.6). Converter implication: the reserved-name advice in §5.


---


## 7. Next Steps


Step 1 is first because the schema's field names and types cannot be settled without it. The padding question (Step 3) is also discharged by registry identity (Step 2), so Step 2 precedes further work there; the rest are engine research and block no converter decision.


1. **Per-field semantics and schema typing** (`FUN_00518e94`, §6.1, §4) — establish what each located-but-unproven field does, so it can be given an adequate name and a correct type: `+0x20` (`name1`), `+0x4C`, `+0x60/+0x64/+0x68`, `+0x6C`, `+0x70`, `+0x7C`. Follow how `FUN_00518e94` consumes the slot count and flag it receives as trailing arguments, and whether `+0x60/+0x64/+0x68` are scale or range. Until each field is named, §5's preserve-raw rule stands; nothing here changes parsing.


2. **Name padding and the length boundary** (`FUN_0035ab88`, §6.2) — overflow past the destination block is already excluded, and shipped data fixes one end of the range with a slot filled to exactly 32 bytes and no terminator (§3.3). Three targets: how bytes beyond the NUL are filled on both the file side and the lookup side, using its literal call sites (C literals into stack buffers) as observable reference behaviour — this sets the §5 padding rule; what any writer does with more than 32 characters, given that no storage exists inside the field; and whether the converter's escape shape re-emits an unterminated slot byte-for-byte, verified by round-tripping one of `plane_a`'s three full-width records (`0x4810`, `0x6d90`, `0xa1f0`) against its original bytes. The deductive chain in §6.2 reaches the same answer through registry identity, so Step 2 should precede further work here.


3. **Registry identity** (§6.6) — trace a Lua `tag_name` lookup to the table object it reads; recover the untracked arguments of `FUN_0025f14c` / `FUN_0050ed80`; check whether `FUN_004ddfa4`'s hash-insert callee reaches `FUN_0036d610` / `FUN_0036d6f4`; decompile the visitor vtables behind `PTR_FUN_006ad908`, `PTR_FUN_006b0838`, `PTR_FUN_006b0820` (vtable labels, not function names); treat `FUN_002715b0` / `FUN_00270b24` as weak candidates only — they are called from the per-area loader `FUN_004ddfa4`, not from a hash context — while `FUN_00290f68` remains unexamined; and resolve the flagged bucket-array-base candidate correction by reading `FUN_0036d498` before adopting or discarding it.


4. **Pin provenance of the walked buffer** (§6.7) — verify the register carry from `FUN_0022d7b4` through `FUN_00272294` into `FUN_00518aa8`; resolve whether `entry+0x08` vs `entry+0x0C` is one descriptor type or two; check whether `FUN_0024dbac`'s `<=` is intentional. Until then the §3.10 conclusions keep the caveats in §3.10.3.


5. **Downstream field semantics** (`FUN_00518e94`, §4) — meaning of `unknown_+0x70`; how the slot count and flag are used downstream; whether `+0x60/+0x64/+0x68` are scale or range.


6. **Enumerate `castle_f`'s `+0x60…+0x6C` values** (§4) — a pure data task, and still the only field group not enumerated for a re-read dump; it would let scale-vs-range be weighed across three samples instead of two.


*Deferred:* endianness (§6.3) settles incidentally via step 3 if the load path is pinned; §6.4 needs no further dumps; a runtime-entity-pool geometry inference was dropped as out of scope and nothing downstream depends on it. `plane_a` was spot-checked rather than enumerated for the size rule, and its payload-value tables and full duplicate census are outstanding data tasks.


---


*End of report — Rev. 18.*