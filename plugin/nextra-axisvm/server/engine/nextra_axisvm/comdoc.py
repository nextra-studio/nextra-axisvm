"""AxisVM's own COM reference (COM_doc <ver>.pdf, shipped in the AxisVM folder) as an index for query {scope:'api'}
(2026-12-16). The type library gives exact signatures but almost no meanings (about 3 % of its members carry a help
string); the PDF says what each call does, what its parameters and error codes mean, and the unit of every record
field. Example: RLineStressValues.lsvSo1 "VonMises stress in SCP 1 [kN/m2]", lsvSeff1 "nonlinear effective stress".

The text is read once per PDF (pypdf, about a minute for 945 pages) by a detached process, so no tool call waits:
until the cache exists, lookups simply have no descriptions.
    python -m nextra_axisvm.comdoc <pdf> <out.json>
Index: {"members": {"IAxisVMX.Member": text}, "ifaces": {"IAxisVMX": text}, "fields": {"RRec.field": text},
        "consts": {"const": text}, "pdf": name}
"""
import glob
import json
import os
import re
import subprocess
import sys
import time

from .core import LOCALDIR

_cache = {}
PARSER = 2          # bump when parse() changes: the cache name carries it, so an old cache is rebuilt

_IFACE = re.compile(r"^I?AxisVM\w+$")
_FUNC = re.compile(r"^([A-Za-z_][\w\*]*)\s+([A-Za-z_]\w*)\s*\((?:\s*\[|\s*\)|\s*$)")
_PROP = re.compile(r"^([A-Za-z_]\w*)\s+([A-Za-z_]\w*)(?:\s*\[[^\]]*\])?\s*[•·]\s*(.*)$")
_REC = re.compile(r"^(R[A-Z]\w*)\s*=\s*\(")
# a record field line starts with its type (fields may be upper case: Rx, Rzz)
_FIELD = re.compile(r"^(double|long|integer|int|short|byte|single|float|boolean|BSTR|WideString|string|ELongBoolean|"
                    r"E[A-Z]\w*|R[A-Z]\w*|SAFEARRAY\S*)\s+([A-Za-z_]\w*)\s+(\S.*)$")
_ENUM = re.compile(r"^enum\s+(E\w+)\s*=\s*\{")
_CONST = re.compile(r"^([a-z]\w*)\s*=\s*([–\-]?\s*(?:0x)?[\w]+)\s*,?\s*\}?\s*(.*)$")
_STOP = re.compile(r"^(Functions|Properties|Records / structures|Error codes|\d+)$")


def parse(text):
    idx = {"members": {}, "ifaces": {}, "fields": {}, "consts": {}}
    lines = [l.strip() for l in text.splitlines()]
    iface, rec, enum, cur, intro = None, None, None, None, None

    def close():
        nonlocal cur
        if cur:
            key, body = cur
            txt = " ".join(x for x in body if x).strip()
            if txt and key not in idx["members"]:
                idx["members"][key] = txt[:900]
        cur = None

    for l in lines:
        if not l or _STOP.match(l):
            if l in ("Functions", "Properties"):
                close()
                intro = None
            continue
        if _IFACE.match(l) and " " not in l:
            close()
            iface, rec, enum = (l if l.startswith("I") else "I" + l), None, None
            intro = []
            idx["ifaces"].setdefault(iface, "")
            continue
        m = _ENUM.match(l)
        if m:
            close()
            enum, rec = m.group(1), None
            continue
        if enum:
            mc = _CONST.match(l)
            if mc and mc.group(3):
                idx["consts"].setdefault(mc.group(1), mc.group(3).strip(" ,}")[:200])
            if "}" in l:
                enum = None
            continue
        m = _REC.match(l)
        if m:
            close()
            rec = m.group(1)
            continue
        if rec:
            if l.startswith(")"):
                rec = None
                continue
            mf = _FIELD.match(l)
            if mf:
                idx["fields"].setdefault("%s.%s" % (rec, mf.group(2)), mf.group(3)[:200])
            continue
        if iface:
            mp = _PROP.match(l)
            mf = None if mp else _FUNC.match(l)
            if mp or mf:
                close()
                intro = None
                name = (mp or mf).group(2)
                cur = ("%s.%s" % (iface, name), [l])
                continue
            if cur is not None:
                if len(cur[1]) < 14:
                    cur[1].append(l)
                continue
            if intro is not None and len(intro) < 14:
                intro.append(l)
                idx["ifaces"][iface] = " ".join(intro)[:900]
    close()
    return idx


def build(pdf, out):
    import pypdf
    reader = pypdf.PdfReader(pdf)
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    idx = parse(text)
    idx["pdf"] = os.path.basename(pdf)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(idx, f)
    os.replace(tmp, out)


def find_pdf(exe):
    """COM_doc*.pdf next to the AxisVM exe in use (27: 'COM_doc 27.pdf', X8: 'COM_doc 18.1.pdf')"""
    pdfs = glob.glob(os.path.join(os.path.dirname(exe or ""), "COM_doc*.pdf")) if exe else []
    return max(pdfs, key=os.path.getmtime) if pdfs else None


def _cache_path(pdf):
    stamp = "%s-%d" % (os.path.basename(pdf), int(os.path.getmtime(pdf)))
    return os.path.join(LOCALDIR, "comdoc-v%d-%s.json" % (PARSER, re.sub(r"[^\w\-]", "_", stamp)))


def get(exe):
    """The index for the AxisVM at `exe`, or None while it is being built (started here, detached) or when the PDF is
    missing."""
    pdf = find_pdf(exe)
    if not pdf:
        return None
    path = _cache_path(pdf)
    if path in _cache:
        return _cache[path]
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                _cache[path] = json.load(f)
            return _cache[path]
        except (OSError, ValueError):
            return None
    lock = path + ".building"
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 600:
        return None
    try:
        os.makedirs(LOCALDIR, exist_ok=True)
        open(lock, "w").close()
        flags = 0x00000008 | 0x00000200 | 0x08000000 if os.name == "nt" else 0   # detached, new group, no window
        engine = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        subprocess.Popen([sys.executable, "-m", "nextra_axisvm.comdoc", pdf, path], cwd=engine, creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except Exception:
        pass
    return None


if __name__ == "__main__":
    try:
        build(sys.argv[1], sys.argv[2])
    finally:
        try:
            os.remove(sys.argv[2] + ".building")
        except OSError:
            pass
