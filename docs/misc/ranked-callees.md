# Ranked callee list (not yet analysed)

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