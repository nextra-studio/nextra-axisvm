"""The files behind memory, docs and the script library: folders, safe read and write, front-matter (phase R: one base,
so memory.py, docs.py and library.py import it without a cycle)."""
import glob
import os
import re
import shutil

from . import toolbox
from .core import APPDIR, NxError, cfg


def user_dir():
    d = cfg("user_dir") or os.path.join(APPDIR, "user")
    for sub in ("workflows", "scripts"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    _seed(d)
    return d


def mem_dir():
    d = cfg("memory_dir") or os.path.join(APPDIR, "memory")
    os.makedirs(os.path.join(d, "library"), exist_ok=True)
    return d


def _p(f):
    return os.path.join(mem_dir(), f)


def _read(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return f.read()
    except OSError:
        return ""


def _write(p, text):
    existed = os.path.exists(p)
    if existed:
        shutil.copyfile(p, p + ".bak")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return ("updated " if existed else "saved ") + p + (" (previous version: .bak)" if existed else "")


def meta(text, key):
    for l in text.replace("\r", "").split("\n")[:12]:
        m = re.match(r"^\s*" + re.escape(key) + r"\s*:\s*(.+?)\s*$", l, re.I)
        if m:
            return m.group(1)
    return None


def _slug(s):
    s = re.sub(r"[^\w\-]+", "_", (s or "").strip()).strip("_")
    if not s:
        raise NxError("name required")
    return s


def workflow_files():
    own = sorted(f for f in glob.glob(os.path.join(user_dir(), "workflows", "*.md"))
                 if not os.path.basename(f).startswith("_") and not toolbox.copy_of(f))
    return own + toolbox.files("workflows", "*.md")


README = """# NextraAxisVM: your folder

Everything here is **yours**. The NextraAxisVM tools read it and pass it to the AI. Plugin updates never touch it.
Files whose names start with `_` are templates and are ignored.

| file / folder | what the AI does with it |
|---|---|
| `preferences.md` | read at the start of every session as standing instructions (units, naming, design code, report style) |
| `workflows/*.md` | the list (name and `when:` line) is shown at session start; the AI opens one when your request matches |
| `scripts/` | your Python scripts; the AI can list and run them (`run {lib:'name'}`). Put a one-line docstring at the top. |

A workflow starts with a `when:` line ("when the user asks for a timber floor check"), then short numbered steps.
"""


def _seed(d):
    for rel, text in (("README.md", README), ("preferences.md", "# Preferences (one `key: value` per line)\n"),
                      (os.path.join("workflows", "_TEMPLATE.md"), "---\nwhen: <one sentence: when to use this>\n---\n1. step\n2. step\nChecks: …\n")):
        p = os.path.join(d, rel)
        if not os.path.exists(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
