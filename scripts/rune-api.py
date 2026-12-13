#!/usr/bin/env python3
"""Turn rustdoc JSON of Rune's crates into the skill's markdown reference (skills/rune/references/).

Usage: scripts/generate.sh <rev> (builds the JSON, then runs this). Direct: rune-api.py <out dir> <crate.json>...
"""
import json, os, re, sys
from collections import defaultdict

# Crates walked from their root, and the name apps use for them (`rune-kit` only re-exports `rune-kit-core`).
# Crates outside Rune whose items `rune` re-exports: listed in INDEX.md as re-exports, not documented here.
FOREIGN = {"accesskit", "objc2_core_foundation", "objc2_core_video", "objc2_io_surface", "parley", "raw_window_handle", "wgpu", "winit"}
SPLIT_METHODS = 120  # a type with more methods gets one file per topic, so each file stays readable whole
ROOTS = {"rune": "rune", "rune_kit_core": "rune_kit"}


class Crate:
    def __init__(self, path):
        with open(path) as f:
            d = json.load(f)
        self.index = {str(k): v for k, v in d["index"].items()}
        self.paths = {str(k): v for k, v in d["paths"].items()}
        self.root = str(d["root"])
        self.name = self.index[self.root]["name"]


# ---------- type printing ----------

def ty(t):
    if t is None:
        return "()"
    if isinstance(t, str):
        return "_" if t == "infer" else t
    (k, v), = t.items()
    if k == "resolved_path":
        return path(v)
    if k == "generic" or k == "primitive":
        return v
    if k == "borrowed_ref":
        lt = (v.get("lifetime") or "") + " " if v.get("lifetime") else ""
        return "&" + lt + ("mut " if v.get("is_mutable") else "") + ty(v["type"])
    if k == "raw_pointer":
        return "*" + ("mut " if v.get("is_mutable") else "const ") + ty(v["type"])
    if k == "slice":
        return "[" + ty(v) + "]"
    if k == "array":
        return "[" + ty(v["type"]) + "; " + str(v["len"]) + "]"
    if k == "tuple":
        return "(" + ", ".join(ty(x) for x in v) + ("," if len(v) == 1 else "") + ")"
    if k == "impl_trait":
        return "impl " + " + ".join(bound(b) for b in v)
    if k == "dyn_trait":
        parts = [path(x["trait"]) for x in v["traits"]]
        if v.get("lifetime"):
            parts.append(v["lifetime"])
        return "dyn " + " + ".join(parts)
    if k == "function_pointer":
        s = v["sig"]
        return "fn(" + ", ".join(ty(a[1]) for a in s["inputs"]) + ")" + ret(s.get("output"))
    if k == "qualified_path":
        tr = v.get("trait")
        st = ty(v["self_type"])
        base = f"<{st} as {path(tr)}>" if tr else st
        return base + "::" + v["name"] + args(v.get("args"))
    if k == "pat":
        return ty(v.get("type"))
    return str(v)


def args(a):
    if not a:
        return ""
    if "angle_bracketed" in a:
        ab = a["angle_bracketed"]
        out = []
        for x in ab.get("args", []):
            (ak, av), = x.items() if isinstance(x, dict) else (("type", x),)
            out.append(ty(av) if ak == "type" else (av if ak == "lifetime" else (av.get("expr", "_") if isinstance(av, dict) else str(av))))
        for c in ab.get("constraints", []):
            b = c.get("binding", {})
            if "equality" in b:
                eq = b["equality"]
                out.append(c["name"] + " = " + (ty(eq["type"]) if "type" in eq else str(eq)))
            elif "constraint" in b:
                out.append(c["name"] + ": " + " + ".join(bound(x) for x in b["constraint"]))
        return "<" + ", ".join(out) + ">" if out else ""
    if "parenthesized" in a:
        p = a["parenthesized"]
        return "(" + ", ".join(ty(x) for x in p["inputs"]) + ")" + ret(p.get("output"))
    return ""


def path(p):
    name = p.get("path") or p.get("name") or "?"
    return name.split("::")[-1] + args(p.get("args"))


def bound(b):
    if isinstance(b, str):
        return b
    (k, v), = b.items()
    if k == "trait_bound":
        m = {"maybe": "?", "maybe_const": "~const "}.get(v.get("modifier"), "")
        return m + path(v["trait"])
    if k == "outlives":
        return v
    if k == "use":
        return "use<" + ", ".join(str(x.get("lifetime", x.get("param", x)) if isinstance(x, dict) else x) for x in v) + ">"
    return str(v)


def ret(o):
    return "" if o is None or o == {"tuple": []} else " -> " + ty(o)


def generics(g, skip_synthetic=True):
    ps = []
    for p in (g or {}).get("params", []):
        (k, v), = p["kind"].items()
        if k == "lifetime":
            ps.append(p["name"])
        elif k == "type":
            if skip_synthetic and v.get("is_synthetic"):
                continue
            bs = v.get("bounds") or []
            ps.append(p["name"] + (": " + " + ".join(bound(b) for b in bs) if bs else ""))
        elif k == "const":
            ps.append("const " + p["name"] + ": " + ty(v["type"]))
    return "<" + ", ".join(ps) + ">" if ps else ""


def where(g):
    out = []
    for w in (g or {}).get("where_predicates", []):
        (k, v), = w.items()
        if k == "bound_predicate":
            out.append(ty(v["type"]) + ": " + " + ".join(bound(b) for b in v["bounds"]))
    return " where " + ", ".join(out) if out else ""


def fn_sig(name, f):
    h = f.get("header", {})
    pre = "".join(w for c, w in (("is_const", "const "), ("is_async", "async "), ("is_unsafe", "unsafe ")) if h.get(c))
    ins = []
    for n, t in f["sig"]["inputs"]:
        if n == "self":
            s = ty(t)
            ins.append("self" if s == "Self" else "&self" if s == "&Self" else "&mut self" if s == "&mut Self" else "self: " + s)
        else:
            ins.append(f"{n}: {ty(t)}")
    return f"{pre}fn {name}{generics(f.get('generics'))}({', '.join(ins)}){ret(f['sig'].get('output'))}{where(f.get('generics'))}"


# ---------- docs ----------

LINK = re.compile(r"\[`?([^\]`]+)`?\]\([^)]*\)|\[`([^\]`]+)`\]|\[([A-Za-z_:]+)\](?!\()")


def clean(doc):
    doc = (doc or "").strip()
    return LINK.sub(lambda m: "`" + (m.group(1) or m.group(2) or m.group(3)) + "`", doc)


def summary(doc):
    para = clean(doc).split("\n\n")[0].replace("\n", " ").strip()
    return para


def full(doc, cap=60):
    lines = clean(doc).splitlines()
    out, fence = [], None
    for l in lines:
        s = l.strip()
        if s.startswith("```"):
            if fence is None:
                tag = s[3:].strip()
                fence = tag
                l = "```rust" if tag in ("", "rust", "no_run", "ignore", "should_panic", "compile_fail") or tag.startswith("rust") else l
            else:
                fence = None
        elif fence is not None and s.startswith("# ") or (fence is not None and s == "#"):
            continue  # rustdoc hidden lines
        out.append(l)
    if len(out) > cap:
        out = out[:cap]
        if sum(1 for l in out if l.strip().startswith("```")) % 2:
            out.append("```")
        out.append("…(cut; full text: the item's doc comment in the Rune checkout)")
    return "\n".join(out)


# ---------- walking ----------

class Gen:
    def __init__(self, crates):
        self.crates = crates
        self.by_name = {c.name: c for c in crates}
        self.items = {}  # (crate, id) -> [crate, item, public paths]
        self.seen = set()
        self.missing = set()  # crates whose re-exported items we had no JSON for
        self.foreign = []  # (name, public path, source path, kind) re-exported from outside Rune

    def lookup(self, crate, iid):
        it = crate.index.get(iid)
        if it is not None:
            return crate, it
        p = crate.paths.get(iid)
        if p:  # item of another crate: find it there by path
            other = self.by_name.get(p["path"][0])
            if other and other is not crate:
                # `paths` may name the defining module in one crate and the re-export in the other.
                hits = [oid for oid, op in other.paths.items()
                        if op.get("crate_id") == 0 and oid in other.index and op["kind"] == p["kind"] and op["path"][-1] == p["path"][-1]]
                hits.sort(key=lambda oid: other.paths[oid]["path"] != p["path"])
                if hits:
                    return other, other.index[hits[0]]
        return crate, None

    def walk(self, crate, mod, prefix):
        for iid in mod["inner"]["module"]["items"]:
            iid = str(iid)
            c, it = self.lookup(crate, iid)
            if it is None or it.get("visibility") != "public" and "use" not in it["inner"]:
                continue
            k = kind(it)
            if k == "use":
                u = it["inner"]["use"]
                if u.get("id") is None:
                    continue
                tc, t = self.lookup(c, str(u["id"]))
                if t is None:
                    p = c.paths.get(str(u["id"]))
                    if p:
                        self.missing.add(p["path"][0])
                        self.foreign.append((u["name"], "::".join(prefix + [u["name"]]), "::".join(p["path"]), p["kind"]))
                    continue
                if u.get("is_glob"):
                    if kind(t) == "module":
                        self.walk(tc, t, prefix)
                    continue
                self.add(tc, t, prefix + [u["name"]])
            else:
                self.add(c, it, prefix + [it["name"]])

    def add(self, c, it, p):
        if is_hidden(it):
            return
        if kind(it) == "module":
            key = ("mod", c.name, it["id"], tuple(p))
            if key in self.seen:
                return
            self.seen.add(key)
            self.walk(c, it, p)
            return
        self.items.setdefault((c.name, it["id"]), [c, it, []])[2].append("::".join(p))

    def public(self):
        """Each item once, at its shortest public path (`rune::El`, not `rune::el::El`)."""
        for c, it, ps in self.items.values():
            yield min(ps, key=lambda x: (x.count("::"), len(x), x)), c, it


def kind(it):
    return next(iter(it["inner"])) if isinstance(it["inner"], dict) else it["inner"]


def is_hidden(it):
    return any("doc(hidden)" in str(a).replace(" ", "") for a in it.get("attrs", []))


def area(crate, it, pub):
    fn = (it.get("span") or {}).get("filename", "")
    m = re.search(r"crates/([^/]+)/src/(.*)\.rs$", fn)
    if not m:
        return crate.name, "misc"
    src_crate, rel = m.group(1), m.group(2)
    parts = rel.split("/")
    top = parts[0]
    if top in ("lib", "mod"):
        top = "root"
    return src_crate, top


# ---------- rendering ----------

def render_item(pubpath, c, it, split):
    k = kind(it)
    v = it["inner"][k]
    name = it["name"]
    out = []
    dep = it.get("deprecation")
    if k == "function":
        out.append(f"### fn {name}")
        out.append(f"`{pubpath}`" + (" — deprecated" if dep else ""))
        out.append("```rust\n" + fn_sig(name, v) + "\n```")
        if it.get("docs"):
            out.append(full(it["docs"], 30))
        return out
    if k in ("struct", "enum", "union", "trait", "type_alias", "constant", "static", "macro", "proc_macro"):
        out.append(f"### {k.replace('_alias', '').replace('constant', 'const')} {name}")
        out.append(f"`{pubpath}`" + (" — deprecated" if dep else ""))
        if k == "type_alias":
            out.append(f"```rust\ntype {name}{generics(v.get('generics'))} = {ty(v['type'])};\n```")
        elif k == "constant":
            out.append(f"```rust\nconst {name}: {ty(v['type'])};\n```")
        elif k == "static":
            out.append(f"```rust\nstatic {name}: {ty(v['type'])};\n```")
        elif k == "struct":
            out.append("```rust\n" + struct_decl(name, v, c) + "\n```")
        elif k == "enum":
            out.append("```rust\n" + enum_decl(name, v, c) + "\n```")
        elif k == "trait":
            out.append("```rust\n" + trait_decl(name, v, c) + "\n```")
        if it.get("docs"):
            out.append(full(it["docs"]))
        if k in ("struct", "enum", "union"):
            out += impl_lines(name, v, c, split)
        return out
    return []


def struct_decl(name, v, c):
    g = generics(v.get("generics"))
    sk = v["kind"]
    if sk == "unit":
        return f"pub struct {name}{g};"
    if "tuple" in sk:
        fs = []
        for f in sk["tuple"]:
            fi = c.index.get(str(f)) if f is not None else None
            fs.append("pub " + ty(fi["inner"]["struct_field"]) if fi and fi.get("visibility") == "public" else "_")
        return f"pub struct {name}{g}({', '.join(fs)});"
    pl = sk.get("plain", {})
    lines = [f"pub struct {name}{g} {{"]
    for f in pl.get("fields", []):
        fi = c.index.get(str(f))
        if not fi or fi.get("visibility") != "public":
            continue
        doc = summary(fi.get("docs"))
        lines.append(f"    pub {fi['name']}: {ty(fi['inner']['struct_field'])}," + (f"  // {doc}" if doc else ""))
    if pl.get("has_stripped_fields"):
        lines.append("    /* private fields */")
    lines.append("}")
    return "\n".join(lines)


def enum_decl(name, v, c):
    lines = [f"pub enum {name}{generics(v.get('generics'))} {{"]
    for vid in v.get("variants", []):
        vi = c.index.get(str(vid))
        if not vi or is_hidden(vi):
            continue
        vk = vi["inner"]["variant"]["kind"]
        s = vi["name"]
        if isinstance(vk, dict) and "tuple" in vk:
            s += "(" + ", ".join(ty(c.index[str(f)]["inner"]["struct_field"]) if f is not None and str(f) in c.index else "_" for f in vk["tuple"]) + ")"
        elif isinstance(vk, dict) and "struct" in vk:
            s += " { " + ", ".join(f"{c.index[str(f)]['name']}: {ty(c.index[str(f)]['inner']['struct_field'])}" for f in vk["struct"]["fields"] if str(f) in c.index) + " }"
        doc = summary(vi.get("docs"))
        lines.append(f"    {s}," + (f"  // {doc}" if doc else ""))
    lines.append("}")
    return "\n".join(lines)


def trait_decl(name, v, c):
    lines = [f"pub trait {name}{generics(v.get('generics'))}" + (": " + " + ".join(bound(b) for b in v["bounds"]) if v.get("bounds") else "") + " {"]
    for iid in v.get("items", []):
        ii = c.index.get(str(iid))
        if not ii:
            continue
        ik = kind(ii)
        doc = summary(ii.get("docs"))
        cm = f"  // {doc}" if doc else ""
        if ik == "function":
            lines.append("    " + fn_sig(ii["name"], ii["inner"]["function"]) + (" { … }" if ii["inner"]["function"].get("has_body") else ";") + cm)
        elif ik == "assoc_type":
            lines.append(f"    type {ii['name']};" + cm)
        elif ik == "assoc_const":
            lines.append(f"    const {ii['name']}: {ty(ii['inner']['assoc_const']['type'])};" + cm)
    lines.append("}")
    return "\n".join(lines)


SKIP_TRAITS = {"Send", "Sync", "Unpin", "UnwindSafe", "RefUnwindSafe", "Freeze", "StructuralPartialEq"}


def sub_area(it):
    """`el/layout/spacing.rs` -> `layout`: the topic a method's impl block lives in."""
    fn = (it.get("span") or {}).get("filename", "")
    parts = re.sub(r".*?/src/", "", fn).removesuffix(".rs").split("/")
    return (parts[1] if len(parts) > 1 else "core").removesuffix(".rs")


def impl_lines(name, v, c, split):
    methods, traits = [], []
    for iid in v.get("impls", []):
        im = c.index.get(str(iid))
        if not im:
            continue
        i = im["inner"]["impl"]
        if i.get("is_synthetic") or i.get("blanket_impl") is not None:
            continue
        if i.get("trait"):
            t = path(i["trait"])
            if t.split("<")[0] not in SKIP_TRAITS:
                traits.append(t)
            continue
        for mid in i.get("items", []):
            m = c.index.get(str(mid))
            if not m or m.get("visibility") != "public" or is_hidden(m):
                continue
            mk = kind(m)
            if mk == "function":
                methods.append((m["name"], fn_sig(m["name"], m["inner"]["function"]), summary(m.get("docs")), m.get("deprecation"), sub_area(m)))
            elif mk == "assoc_const" or mk == "constant":
                t = m["inner"][mk].get("type")
                methods.append((m["name"], f"const {m['name']}: {ty(t)}", summary(m.get("docs")), m.get("deprecation"), sub_area(m)))
    out = []
    line = lambda n, sig, doc, dep: f"- `{name}::{n}` `{sig}`" + (" *(deprecated)*" if dep else "") + (f" — {doc}" if doc else "")
    if len(methods) > SPLIT_METHODS:
        by = defaultdict(list)
        for n, sig, doc, dep, sub in methods:
            by[sub].append(line(n, sig, doc, dep))
        for sub, ls in sorted(by.items()):
            split[f"{name}-{sub}"] = [f"## {name} methods: {sub}", ""] + ls
        out.append(f"\n**{name} methods** ({len(methods)}) are split by topic into: " + ", ".join(f"`{{prefix}}{name}-{sub}.md`" for sub in sorted(by)))
    elif methods:
        out.append(f"\n**{name} methods**")
        out += [line(*m[:4]) for m in methods]
    if traits:
        out.append(f"\n**Implements:** " + ", ".join(f"`{t}`" for t in sorted(set(traits))))
    return out


def main():
    out_dir, files = sys.argv[1], sys.argv[2:]
    crates = [Crate(f) for f in files]
    gen = Gen(crates)
    for c in crates:
        if c.name in ROOTS:
            gen.walk(c, c.index[c.root], [ROOTS[c.name]])

    groups = defaultdict(list)
    for pub, c, it in gen.public():
        top = pub.split("::")[0]
        src, a = area(c, it, pub)
        groups[(top, src, a)].append((pub, c, it))

    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        if f.endswith(".md"):
            os.remove(os.path.join(out_dir, f))

    index = []
    files_out = []
    for (top, src, a), items in sorted(groups.items()):
        items.sort(key=lambda x: (order(kind(x[2])), x[2]["name"].lower()))
        own = {v: k.replace("_", "-") for k, v in ROOTS.items()}[top]
        fname = f"{top}--{a}.md" if src == own else f"{top}--{src.removeprefix('rune-')}-{a}.md"
        body = [f"# `{top}` · {src}/src/{a}", "", f"Generated by `scripts/generate.sh`; don't edit. Guide: `SKILL.md`.", ""]
        for pub, c, it in items:
            split = {}
            body += [l.replace("{prefix}", f"{top}--") for l in render_item(pub, c, it, split)]
            for sname, ls in split.items():
                sf = f"{top}--{sname}.md"
                files_out.append((sf, "\n".join([f"# `{pub}` methods", "", "Generated by `scripts/generate.sh`; don't edit. The type itself: `" + fname + "`.", ""] + ls) + "\n"))
            body.append("")
            index.append((it["name"], kind(it), pub, fname))
        files_out.append((fname, "\n".join(body) + "\n"))
    for fname, text in files_out:
        with open(os.path.join(out_dir, fname), "w") as f:
            f.write(text)

    for n, pub, src, k in gen.foreign:
        if src.split("::")[0] in FOREIGN:
            index.append((n, k, pub, f"re-export of `{src}` (see that crate's docs)"))
    with open(os.path.join(out_dir, "INDEX.md"), "w") as f:
        f.write("# Rune API index\n\nEvery public item: name, kind, path, file. Find one: `grep -w NAME references/INDEX.md`. Generated by `scripts/generate.sh`; don't edit.\n\n")
        for n, k, p, fn in sorted(index, key=lambda x: (x[0].lower(), x[2])):
            f.write(f"{n} | {k} | {p} | {fn}\n")
    if gen.missing - {"std", "core", "alloc"} - FOREIGN:
        print("warning: add to scripts/generate.sh to resolve their re-exports:", ", ".join(sorted(gen.missing)), file=sys.stderr)
    print(f"{len(index)} items in {len(files_out)} files -> {out_dir}")


def order(k):
    return {"struct": 0, "enum": 1, "trait": 2, "type_alias": 3, "function": 4, "constant": 5, "static": 6, "macro": 7}.get(k, 9)


if __name__ == "__main__":
    main()
