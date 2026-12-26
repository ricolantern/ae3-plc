# ae3-plc - Ape Escape 3 `.plc` tooling
Houses the results and ground-work of largely ongoing independent research -- with help of the [Saru3VfiTool](https://github.com/mthsk/Saru3VfiTool) -- targeted at `.plc` files found within `data.bin`.
The ultimate goal is self-improvement in finding out how the game functions internally, with the added bonus of discovering development remnants & enabling game modification.
> [!NOTE]
> This repository does not contain game assets and is for learning purposes only.

> [!WARNING]
> ## LLM Disclosure
> *No LLMs are used in any of my repositories nor work unless stated explicitly for each.*
>
> I use an offline, local model running solely on my single dedicated graphics card to support my research in this repository.
> It is involved in:
> - **Hex dump analysis sessions** -- this was step 1 in reversing the `.plc` format and resulted in several early [report](./docs/report.md) revisions (the ground work).
> - **Ghidra function analysis sessions** -- routine where I supply function batches of suspected `.plc` relevance to the model for cross-analysis with the [report](./docs/report.md), with the goal of finding code that interacts with this file format in any way. The model is not connected to anything; I drive.
> - **Maintaining documentation** -- analysis sessions are summarized into a large list of edits that need to be made to the [report](./docs/report.md) based on new findings. Doing this by hand for a document of this scale and complexity is extremely time consuming and error-prone; I instead spend a good amount of time refining proposed edits and ensuring the information contained is sound. Often one or more days are dedicated to this; I read & comprehend thoroughly.
> - **(experimental) Code generation** -- I am a professional programmer with 8+ years of experience and have never used an LLM to generate code before; this project is me experimenting with it. I provide strict guidelines and patterns to use, and seek to understand when it outputs something I do not (yet) understand. It is thoroughly reprimanded otherwise. With this in mind, all code in this repository is code that I comprehend and chose to not have directly written myself, despite capability.
>
> (Re-)used prompts can be found under [docs/prompts](./docs/prompts).<br/>
> This README.md is hand-written.
## About `placeholder.plc` Files
Each stage's area contains exactly one `.plc` file and names are shared across each (the engine hard-references this): `debug/[region]/stage/[area_name]/placeholder.plc`.

At first glance the name "placeholder" indicates these files are of no importance -- a developer artifact.
This couldn't be further from the truth.
*`.plc` files define **spawn anchors** (tag-name, position, rotation, etc.) which are then referenced directly by `.luc` files (sibling file of `.plc`; also present in every area folder; compiled lua) in order to instantiate entities.*

For example, in order to spawn a monkey on area load, `.luc` would perform a call:
```lua
new_ent("Monkey", {name = "ape_wod_05a", tag_name = "ape_05a"})
```
`tag_name` directly defines which `.plc` entry the engine should reference as a spawn anchor for this monkey. If it's not present in `.plc`, the monkey will not spawn.

At the time of writing, `placeholder.plc` files can be somewhat simplified to "files responsible for defining game object metadata".
**Important note:** `.plc` does *not* contain instructions responsible for constructing the map/collision geometry of an area. It is currently unknown how this is done.
## Usage
`ae3plc` can be invoked through either the project's `uv run ae3plc ...` or the standard `python ae3plc ...` syntax.
Invoke `ae3plc -h` for a list of commands.