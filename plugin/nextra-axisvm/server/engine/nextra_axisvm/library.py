"""Script library for `run {lib:'name'}`: the user's scripts, the AI's saved ones and the bundled ones (split out of memory.py, phase R)."""
import glob
import os

from . import toolbox
from .core import NxError, cfg, trunc
from .store import user_dir, mem_dir, _read, _write, _slug


def lib_dirs():
    from .docs import skill_dir     # docs imports this module
    dirs = [os.path.join(mem_dir(), "library"), os.path.join(user_dir(), "scripts"), os.path.join(skill_dir() or "", "library")]
    dirs += list(cfg("library_dirs") or [])
    seen, out = set(), []
    for d in dirs:
        if d and os.path.isdir(d) and d.lower() not in seen:
            seen.add(d.lower())
            out.append(d)
    return out


def lib_files():
    for d in lib_dirs():
        for f in sorted(glob.glob(os.path.join(d, "**", "*.py"), recursive=True))[:400]:
            if not toolbox.copy_of(f):
                yield f
    yield from toolbox.files("scripts", "*.py")


def lib_summary(path):
    for l in _read(path).splitlines()[:25]:
        t = l.strip().strip("\"'#/* ")
        if len(t) > 3 and not t.startswith(("import", "from ", "!", "r:")):
            return trunc(t, 90)
    return ""


def lib_index(filt=None, cap=40):
    out = []
    for f in lib_files():
        name = os.path.splitext(os.path.basename(f))[0]
        s = lib_summary(f)
        if filt and filt.lower() not in (name + " " + s).lower():
            continue
        if len(out) >= cap:
            out.append("…")
            break
        out.append("- %s: %s" % (name, s))
    return "\n".join(out) if out else "(empty)"


def lib_find(name):
    if os.path.isfile(name):
        return name
    n = os.path.splitext(os.path.basename(name))[0].lower()
    hits = [f for f in lib_files() if os.path.splitext(os.path.basename(f))[0].lower() == n]
    if not hits:
        near = [os.path.splitext(os.path.basename(f))[0] for f in lib_files() if n in f.lower()][:5]
        raise NxError("library script '%s' not found" % name, "similar: %s · list: query {scope:'library'}" % ", ".join(near))
    return hits[0]


def lib_save(name, code, doc=None):
    name = _slug(name)
    if doc and not code.lstrip().startswith(('"""', "'''", "#")):
        code = '"""%s"""\n%s' % (doc, code)
    return _write(os.path.join(mem_dir(), "library", name + ".py"), code)
