"""Skill docs served through query {scope:'docs'} and the one-call task context query {scope:'context'} (split out of memory.py, phase R)."""
import glob
import os
import re
from collections import Counter

from . import toolbox
from .core import ENGINE_DIR, NxError, cfg, trunc
from .store import user_dir, _read, meta, workflow_files
from .library import lib_files, lib_summary


def skill_dir():
    d = cfg("skill_dir")
    if d and os.path.isdir(d):
        return d
    for rel in ("../skill/nextra-axisvm", "../skills/nextra-axisvm", "../../skills/nextra-axisvm", "skill"):
        p = os.path.normpath(os.path.join(ENGINE_DIR, rel))
        if os.path.isfile(os.path.join(p, "SKILL.md")):
            return p
    return None


def docs(topic, r):
    sd = skill_dir()
    files = []
    pref = os.path.join(user_dir(), "preferences.md")
    user = [(pref, "preferences.md")] + [(f, "workflows/" + os.path.basename(f)) for f in workflow_files()]
    rel = {f: rr for f, rr in user}
    files += [f for f, _ in user]
    if sd:
        for f in sorted(glob.glob(os.path.join(sd, "**", "*.md"), recursive=True)):
            files.append(f)
            rel[f] = os.path.relpath(f, sd).replace("\\", "/")
    for f, name in toolbox.pages():
        files.append(f)
        rel[f] = name
    if topic and topic.lower() in ("skills/" + toolbox.ID, toolbox.ID):
        topic = "skills/%s/SKILL.md" % toolbox.ID
    if not topic:
        for f in files:
            if os.path.basename(f).startswith("_"):
                continue
            t = _read(f)
            head = meta(t, "description") or meta(t, "when") or next((l for l in t.splitlines() if l.startswith("# ")), "")
            r.line("- %s%s: %s" % (rel[f], " (yours)" if f in dict(user) else "", trunc(head.lstrip("# "), 100)))
        r.line("skill folder: %s (Rhino exporter: %s)" % (sd, os.path.join(sd or "", "rhino", "rhino_export.py")))
        r.line("read: query {scope:'docs', filter:'shorthand'} · a section: 'shorthand#loads' · a keyword")
        return
    section = None
    if "#" in topic:
        topic, section = topic.split("#", 1)
    want = topic if topic.endswith(".md") else topic + ".md"
    hit = next((f for f in files if rel[f].lower() == want.lower()), None) or \
        next((f for f in files if os.path.splitext(os.path.basename(f))[0].lower() == topic.lower()), None)
    if hit and not section:
        r.line(_read(hit).rstrip())
        return
    kw = (section or topic).lower()
    n = 0
    for f in ([hit] if hit else files):
        lines = _read(f).splitlines()
        for i, l in enumerate(lines):
            if not l.startswith("#") or kw not in l.lower():
                continue
            lvl = len(l) - len(l.lstrip("#"))
            j = i + 1
            while j < len(lines) and not (lines[j].startswith("#") and len(lines[j]) - len(lines[j].lstrip("#")) <= lvl):
                j += 1
            r.line("[%s]\n%s" % (rel[f], "\n".join(lines[i:min(j, i + 80)])))
            n += 1
            if n >= 3:
                return
    if n == 0:
        # no heading matches: the lines that contain the word, with the heading they sit under
        for f in ([hit] if hit else files):
            head = ""
            for l in _read(f).splitlines():
                if l.startswith("#"):
                    head = l.lstrip("# ")
                elif kw in l.lower() and n < 12:
                    r.line("[%s#%s] %s" % (rel[f], head, trunc(l.strip(), 300)))
                    n += 1
    if n == 0:
        r.line("no doc section or line matches '%s'. Files: %s" % (kw, ", ".join(rel[f] for f in files)))


# ------------------------------------------------------------------ task context (phase G1)
_STOP = set("the a an and or of to in on at for with by from into onto it its this that these those all every some make add put "
            "create set get show give use do please my me model axisvm want need new".split())
_SYN = {"udl": "load", "distributed": "load", "girder": "beam", "joist": "beam", "post": "column", "pillar": "column",
        "floor": "slab", "deck": "slab", "plate": "slab", "brace": "truss", "diagonal": "truss", "hinge": "release",
        "pin": "pinned", "fix": "fixed", "clamp": "fixed", "dead": "self", "permanent": "self", "imposed": "case",
        "live": "case", "combination": "combo", "deflection": "displacement", "reaction": "support", "steel": "s",
        "concrete": "c30", "wood": "timber", "glulam": "timber", "col": "column", "selected": "sel", "selection": "sel",
        "utilisation": "design", "utilization": "design", "unity": "design", "soil": "foundation", "mises": "stresses",
        "edge": "edges", "wall": "line_supports"}


def _task_words(t):
    out = []
    for w in re.split(r"[^a-z0-9]+", (t or "").lower()):
        if len(w) < 3 or w in _STOP:
            continue
        w = w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "is", "us")) else w
        out.append(w)
        if w in _SYN:
            out.append(_SYN[w])
    return list(dict.fromkeys(out))


def context(task, max_bytes=4000):
    """One call for a task: the shorthand lines, library scripts and API members that match its words, under a byte budget,
    with the next calls. Replaces several docs / api / library look-ups (as the native agent's get_task_context does, but
    shorthand first)."""
    ws = _task_words(task)
    if not ws:
        raise NxError("context needs a task in words", "query {scope:'context', filter:'two-bay steel frame with a slab and live load'}")

    def hits(text):
        t = text.lower()
        return [w for w in ws if re.search(r"(?<![a-z0-9])" + re.escape(w), t)]

    parts, sd = [], skill_dir()
    # query recipes (results.md, design.md): "question | call" rows; a results or design question gets them first
    recipes = []
    for name in ("results.md", "design.md"):
        p = os.path.join(sd or "", name)
        if not sd or not os.path.exists(p):
            continue
        for l in _read(p).splitlines():
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if l.startswith("|") and len(cells) >= 2 and "`" in cells[1] and not set(cells[0]) <= set("-: "):
                h = hits(cells[0] + " " + cells[1])
                mc = re.search(r"`\{([^`]*)\}`(.*)", cells[1])
                if h and mc:
                    note = mc.group(2).strip()
                    recipes.append((len(set(h)), "%s → query {scope:'results', %s}%s" % (cells[0], mc.group(1), "  " + note if note else "")))
    recipes.sort(key=lambda x: -x[0])
    # a results / design question (not a build request): recipes first and less edit grammar
    build = re.search(r"\b(add|make|put|create|build|draw|model|place|assign|set|define|apply|insert|copy|move|delete)\b", (task or "").lower())
    result_words = re.search(r"\b(max\w*|min\w*|largest|biggest|highest|governing|utili[sz]\w*|stress\w*|reaction\w*|"
                             r"deflection\w*|displacement\w*|pressure|forces?|moments?|shear|tension|compression|results?|"
                             r"envelope|mises|which|how much|what is)\b", (task or "").lower())
    # a question about run code (the COM API): the cheat sheet's rows and gotchas (api/axisvm-com.md) come first
    code_q = re.search(r"\b(run|python|script|code|com|api|records?|kit|pyaxisvm|comtypes)\b", (task or "").lower())
    asks = bool(recipes) and recipes[0][0] >= 2 and bool(result_words) and not build and not code_q
    if code_q:
        p = os.path.join(sd or "", "api", "axisvm-com.md")
        rows, head = [], ""
        if sd and os.path.exists(p):
            for l in _read(p).splitlines():
                if l.startswith("#"):
                    head = l.lstrip("# ").strip()
                    continue
                cells = [c.strip() for c in l.strip().strip("|").split("|")]
                if l.startswith("|") and (len(cells) < 2 or set(cells[0]) <= set("-: ") or cells[0] in ("task", "result")):
                    continue
                if l.startswith("|") or l.startswith("- "):
                    rows.append((hits(head + " " + l), len(rows), trunc(l.strip().strip("|").strip().replace(" | ", ": ", 1), 420)))
        rdf = Counter(w for h, _, _ in rows for w in h)
        rows = [(sum(1.0 / rdf[w] for w in h), k, l) for h, k, l in rows if h]
        rows.sort(key=lambda x: (-x[0], x[1]))
        if rows:
            parts.append("run code (docs: api/axisvm-com.md; exact signatures: query {scope:'api', filter:'Interface.Member'}):\n"
                         + "\n".join(l for _, _, l in rows[:6]))
    if recipes and result_words:
        parts.append("results / design recipes (docs: results.md, design.md):\n" + "\n".join(x for _, x in recipes[:(2 if code_q else 6)]))
    # shorthand: the example lines of the grammar (code blocks), best first
    lines = []
    for name in ("shorthand.md", "shorthand-more.md", "design.md"):
        p = os.path.join(sd or "", name)
        if not sd or not os.path.exists(p):
            continue
        inb = False
        for l in _read(p).splitlines():
            if l.startswith("```"):
                inb = not inb
                continue
            if inb and l.strip():
                lines.append((hits(l), len(lines), l.rstrip()))
            elif not inb and "`" in l and not l.startswith(("#", "description:", "|", "- **")):
                lines.append((hits(l), len(lines), trunc(l.strip(), 300)))     # grammar given in prose ("`design steel l1-l4` …")
    # rare words count more ("wind" over "load"); a word on more than a tenth of the lines says little about the task
    df = Counter(w for h, _, _ in lines for w in h)
    common = {w for w, n in df.items() if n > max(3, len(lines) // 10)}
    # a line with a rare word ranks above every line with common words only; common ones still fill the list
    lines = [(sum(1.0 / df[w] for w in h) + (1.0 if set(h) - common else 0.0), bool(set(h) - common), k, l) for h, k, l in lines if h]
    n_specific = sum(1 for _, sp, _, _ in lines if sp)
    lines = [(sc, k, l) for sc, _, k, l in lines]
    lines.sort(key=lambda x: (-x[0], x[1]))
    if lines:
        parts.append("shorthand (edit {ops:'…'}, one action per line, one undo step)%s:\n" % ("" if n_specific else ", nothing specific to this task")
                     + "\n".join(l for _, _, l in lines[:(4 if asks else 14) if n_specific >= 4 else max(1, n_specific)]))
    # library scripts (yours and the bundled ones)
    libs = []
    for f in lib_files():
        nm = os.path.splitext(os.path.basename(f))[0]
        sc = len(set(hits(nm.replace("_", " ") + " " + lib_summary(f))) - common)
        if sc:
            libs.append((sc, "- %s: %s" % (nm, lib_summary(f))))
    libs.sort(key=lambda x: -x[0])
    if libs:
        parts.append("library scripts (run {lib:'name', args:{…}}):\n" + "\n".join(x for _, x in libs[:5]))
    # API members, only when the shorthand does not cover the task well
    if n_specific < 4 and not asks:
        try:
            from . import apidocs
            parts.append("API (run code; details: query {scope:'api', filter:'Interface.Member'}):\n" + trunc(apidocs.search(" ".join(ws[:6]), 6), 1500))
        except Exception as e:
            parts.append("API index not available here (%s)" % str(e)[:80])
    parts.append("next: edit {ops:'…'} with lines like these (batch the whole model in one call) · more grammar: query {scope:'docs', filter:'shorthand#<section>'} · "
                 "beyond the shorthand: a library script, then run code")
    out, used = [], 0
    for p in parts:
        if used + len(p) > max_bytes:
            out.append(trunc(p, max(200, max_bytes - used)))
            break
        out.append(p)
        used += len(p) + 2
    return "\n\n".join(out)
