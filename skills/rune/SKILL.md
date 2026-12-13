---
name: rune
description: Complete API reference for Rune (github.com/anomalyco/rune), the Rust GPU UI framework, and its component kit rune_kit. Use whenever code uses `rune` or `rune_kit` (El, Cx, Tx, Kit, row/col/text, Button, Select, windows, popups, motion, scroll) instead of web search, docs.rs or reading Rune's sources.
---

# Rune

Rune is not on docs.rs and models don't know it. Every public item of `rune` and `rune_kit` is in `references/`: signatures, fields, variants, methods and their doc comments (examples included). Look things up there; don't guess names from other UI frameworks.

## Check the version first

`references/REV` is the Rune commit this reference was made from. Compare it with the `rev` of `rune` in the app's `Cargo.toml`.

- Same: use `references/` as is.
- Different: the API may differ. Install the skill from the tag `rune-<first 7 chars of the app's rev>` if one exists, or regenerate locally with `scripts/generate.sh <rev>` from the skill's repository. If neither is possible, say so and treat surprising names as suspect.

## Find anything

Files are long: grep, then read from the line it finds. Never read a whole file.

```sh
R=references   # relative to this skill's folder
grep -w NAME $R/INDEX.md                        # -> name | kind | path | file
grep -n '^### .* NAME$' $R/<file>               # the item: signature, docs, methods
grep -rn '`Type::method`' $R/                   # one method, wherever it is listed
grep -rln 'keyword' $R/ | head                  # by topic when the name is unknown
```

- `El` and `Tx` have so many methods that they're split by topic: `rune--El-layout.md`, `rune--El-visuals.md`, `rune--El-handlers.md`, `rune--El-text.md`, `rune--El-scroll.md`, `rune--El-motion.md`, `rune--El-a11y.md`, `rune--Tx-*.md`, …
- `path` in `INDEX.md` is the shortest public path: import it as written (`rune::El`, `rune_kit::Button`). `rune_kit` items live in `rune-kit-core`; apps depend on `rune-kit`, which re-exports them all.
- Concepts (views and state, derived data, layout rules, motion, key routing, windows, launching fast, accessibility; kit setup and components): `references/GUIDE-rune.md`, `references/GUIDE-rune-kit.md`. Links in them point into Rune's repository.
- Items re-exported from outside Rune (`winit`, `wgpu`, `parley`, `accesskit`) are only listed in `INDEX.md`; see those crates' docs.
- The reference is built on macOS: items only on Windows, Linux, web or mobile (`#[cfg]`) may be missing. `Markdown` and `mermaid` need `rune-kit`'s `markdown` / `mermaid` features.

## Essentials

- A view is a plain function from state to an `El` tree: `row()`, `col()`, `el()`, `text(s)`, `icon(&ICON, size)`, `spacer()`, chained with builders and `.child(..)` / `.children(..)`. Siblings that come, go or move need a stable `.key(..)`.
- `Cx` is the view context (window size, system dark mode, reduced motion, time); `Tx` is what a handler gets (popup menus, focus, clipboard, open URL, windows, `instant()` to skip motion for one change).
- Handlers: `.on_press(|s: &mut S| ..)` or `|s: &mut S, tx: &mut Tx| ..`; also `on_double_press`, `on_secondary_press`, `on_drag`, `on_hover_change`. Background work returns through the app handle, never by blocking a view.
- A growing child with truncated text also needs `.min_w(0.0)`.
- Parent reveals child on hover: parent `.hover_group()`, child `.group_opacity(rest, hovered)` (also `group_color`, `group_fill`, `group_scale`).
- Kit: `Kit` holds tokens (`k.c` colours, `k.ty` type, `k.radius`, `k.motion` springs) and helpers (`k.interactive(el)`, `k.text_size(pt)`). Components are builders ended by `.build(&k)` (menus and pickers take a layer too).
- `.motion(spring)` glides layout and paint changes. Loops (`.cycle(..)`, `.sequence(..)`) draw every frame: add them only while the thing really runs, and respect `cx.is_reduced_motion()`.
- Long lists: `.virtual_rows(..)`. Scrolling: `.scroll(ScrollSpec { .. })`.

When the reference lacks something, check the guides, then say what's missing rather than inventing an API.
