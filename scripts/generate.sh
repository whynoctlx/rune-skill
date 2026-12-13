#!/usr/bin/env bash
# Regenerates skills/rune/references/ for one Rune rev: scripts/generate.sh [rev] (default: tip of `dev`).
# Builds rustdoc JSON inside a Rune checkout (its own workspace, toolchain and [patch.crates-io]),
# then turns it into markdown. Needs git, rustup, python3.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=https://github.com/anomalyco/rune
rev=${1:-$(git ls-remote "$repo" refs/heads/dev | cut -f1)}
cache=${RUNE_SKILL_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/rune-skill}
src=$cache/rune
out=$PWD/skills/rune/references

[ -d "$src/.git" ] || git init -q "$src"
git -C "$src" fetch -q --depth 1 "$repo" "$rev"
git -C "$src" checkout -q --force FETCH_HEAD
rev=$(git -C "$src" rev-parse HEAD)

export RUSTC_BOOTSTRAP=1 # rustdoc's JSON output is unstable; stable rustdoc emits it with this
export CARGO_TARGET_DIR=$cache/target

# `rune` and `rune-kit-core` are walked from their roots; the rest only resolve what `rune` re-exports.
crates=(rune rune-kit-core rune-headless rune-core rune-text rune-edit rune-image rune-motion rune-media rune-transfer
  rune-paint rune-present rune-gpu rune-spell rune-justify rune-render rune-taffy rune-staging rune-preview rune-highlights rune-mermaid)
members=$(cd "$src" && cargo metadata -q --no-deps --format-version 1 | python3 -c 'import json,sys; print(" ".join(p["name"] for p in json.load(sys.stdin)["packages"]))')

json=()
for c in "${crates[@]}"; do
  [[ " $members " == *" $c "* ]] || { echo "skip $c: not in Rune at $rev" >&2; continue; }
  # `rune-kit` (what apps use) re-exports `rune-kit-core` with `studio` on; markdown/mermaid are opt-in there.
  features=(); [ "$c" = rune-kit-core ] && features=(--features studio,markdown,mermaid)
  # Hidden modules too: `rune` re-exports public items from `#[doc(hidden)]` modules of its crates.
  (cd "$src" && cargo rustdoc -q -p "$c" --lib ${features[@]+"${features[@]}"} -- -Z unstable-options --output-format json --document-hidden-items)
  json+=("$CARGO_TARGET_DIR/doc/${c//-/_}.json")
done

python3 scripts/rune-api.py "$out" "${json[@]}"
cp "$src/crates/rune/README.md" "$out/GUIDE-rune.md"
cp "$src/crates/rune-kit/README.md" "$out/GUIDE-rune-kit.md"
printf '%s\n' "$rev" > "$out/REV"
echo "rune $rev -> $out"
