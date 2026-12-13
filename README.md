# rune-skill

An [Agent Skill](https://agentskills.io) with the complete API of [Rune](https://github.com/anomalyco/rune), the Rust GPU UI framework, and its component kit `rune_kit`. Rune isn't on docs.rs and models don't know it, so agents guess names or crawl its sources. With this skill they grep a generated reference instead: every public item's signature, fields, variants, methods and doc comments, plus Rune's own guides.

## Install

Pick the tag that matches the `rev` of `rune` in your `Cargo.toml`: `rune-<first 7 chars of rev>` (`main` follows Rune's `dev`).

**Claude Code**

```
/plugin marketplace add whynoctlx/rune-skill
/plugin install rune@rune-skill
```

**Any agent that reads skills** (Claude Code, Codex, Gemini CLI, Cursor, …): copy `skills/rune/` into the project's skills folder (`.claude/skills/rune/`, `.agents/skills/rune/`, …):

```sh
git clone --depth 1 --branch rune-<rev7> https://github.com/whynoctlx/rune-skill /tmp/rune-skill
cp -R /tmp/rune-skill/skills/rune .claude/skills/
```

Agents without skills: point your `AGENTS.md` at `skills/rune/SKILL.md`.

## Your exact rev

No tag for your rev? Generate it (needs git, rustup, python3; about a minute after Rune's dependencies are fetched):

```sh
scripts/generate.sh <rune rev>   # writes skills/rune/references/
```

It builds rustdoc JSON in a Rune checkout under `~/.cache/rune-skill` (set `RUNE_SKILL_CACHE` to move it) and turns it into markdown with `scripts/rune-api.py`.

## How it stays current

`.github/workflows/sync.yml` runs daily on macOS: when Rune's `dev` has moved, it regenerates the reference, commits it, and tags `rune-<rev7>`. Run it by hand (Actions › sync) with a `rev` to add an older one.

## Limits

- Built on macOS: items behind another platform's `#[cfg]` may be missing.
- `rune_kit` is documented with `studio`, `markdown` and `mermaid` on.
- Items Rune re-exports from `winit`, `wgpu`, `parley` and `accesskit` are listed, not documented.

## License

MIT (`LICENSE`). The reference is derived from Rune, also MIT: see `NOTICE`.
