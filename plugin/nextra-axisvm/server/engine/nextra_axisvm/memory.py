"""User memory (same contract as NextraRhinoGh), stored in %APPDATA%/NextraAxisVM:

  user/preferences.md     standing instructions, shown at every session start (memory list)
  user/workflows/*.md     index (name + `when:`) at session start, full text on demand (query docs)
  user/scripts/           the user's Python scripts for `run {lib:'name'}`
  toolbox.txt             on / off: the switch for Nextra Toolbox for AxisVM (toolbox.py)
  memory/rules.md         learned rules, only written after the user approved them (compact -> set_rules)
  memory/mistakes.log     raw error log (auto + manual)
  memory/library/         scripts saved by the AI (run save_as / memory save_script)
Nothing here is overwritten by plugin updates. Files starting with "_" are templates.
"""
import json
import os
import re
import time
from collections import Counter

from . import toolbox
from .core import STATE, NxError, trunc
from .store import user_dir, mem_dir, _p, _read, _write, meta, _slug, workflow_files  # noqa: F401 (memory.<name> for every caller)

PREFS_CAP, RULES_CAP = 1500, 2000


# ------------------------------------------------------------------ mistakes
def autolog(kind, sig, fix=None):
    if os.environ.get("NEXTRA_NO_AUTOLOG"):        # test suites: their deliberate errors are not the user's mistakes
        return
    try:
        sig = trunc(re.sub(r"\s+", " ", sig), 160)
        if _environment(sig):                        # AxisVM closed, add-on not loaded, COM crash: not a lesson to learn
            return
        path = _p("mistakes.log")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, "sig": sig, "fix": fix}) + "\n")
        if os.path.getsize(path) > LOG_CAP:          # keep the newest half
            lines = _read(path).splitlines()
            _write(path, "\n".join(lines[len(lines) // 2:]) + "\n")
        STATE["mem.lastsig"] = sig
    except Exception:
        pass


LOG_CAP = 200000
_ENV = re.compile(r"not reachable|no longer reachable|not running|add-on is not loaded|not loaded in it|Catastrophic failure|"
                  r"rejected the call|asked to retry|RPC server|not connected|dialog open", re.I)


def _environment(sig):
    """An error of the surroundings (AxisVM closed or busy, add-on missing), not of how a tool was used."""
    return bool(_ENV.search(sig or ""))


def _mistakes():
    out = []
    for line in _read(_p("mistakes.log")).splitlines():
        try:
            m = json.loads(line)
        except Exception:
            continue
        if m.get("kind") == "manual" or not _environment(m.get("sig")):
            out.append(m)
    return out


def recurring_hint():
    sig = STATE.pop("mem.lastsig", None)
    if not sig or STATE.get("mem.hinted." + sig):
        return None
    n = sum(1 for m in _mistakes() if m.get("sig") == sig)
    if n < 3:
        return None
    STATE["mem.hinted." + sig] = True
    return ("recurring mistake (%dx): %s. After fixing, record the lesson: memory {action:'log_mistake', text, fix}; "
            "later memory {action:'compact'}." % (n, sig))


# ------------------------------------------------------------------ preferences / workflows
def _pref_key(line):
    m = re.match(r"^([\w \-/]{1,30}):", line.lstrip("- ").strip())
    return m.group(1).strip().lower() if m else None


def _active(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    lines = [l for l in text.splitlines() if not l.lstrip().startswith("//") and not l.startswith("# ")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def save_pref(text):
    text = text.strip().lstrip("- ").strip()
    key = _pref_key(text)
    if not key:
        raise NxError("a preference is one short `key: value` line", "example: units: kN and m, report forces in kN")
    p = os.path.join(user_dir(), "preferences.md")
    lines = _read(p).replace("\r", "").rstrip("\n").split("\n")
    idx = next((i for i, l in enumerate(lines) if _pref_key(l) == key), -1)
    if idx >= 0:
        lines[idx] = "- " + text
    else:
        lines.append("- " + text)
    new = "\n".join(lines).rstrip() + "\n"
    if len(_active(new)) > PREFS_CAP:
        raise NxError("preferences would exceed %d chars" % PREFS_CAP, "merge them: memory {action:'set_prefs', text:'…all…'}")
    _write(p, new)
    return ("pref updated in " if idx >= 0 else "pref added to ") + p


def set_prefs(text):
    new = (text or "").strip() + "\n"
    if len(_active(new)) > PREFS_CAP:
        raise NxError("preferences would exceed %d chars" % PREFS_CAP, "drop stale lines, one rule per line")
    return _write(os.path.join(user_dir(), "preferences.md"), new)


def save_workflow(name, text, when):
    text = (text or "").replace("\r\n", "\n").strip()
    if not meta(text, "when"):
        if not when:
            raise NxError("a workflow needs `when` (one sentence: when should it be used?)", "memory {action:'save_workflow', name, when, text}")
        text = "---\nwhen: %s\n---\n%s" % (when.strip(), text)
    if len(text) > 4000:
        raise NxError("workflow exceeds 4000 chars", "keep steps and checks concise; long code belongs in a library script")
    return _write(os.path.join(user_dir(), "workflows", _slug(name) + ".md"), text + "\n")


# ------------------------------------------------------------------ session + tool
def session_text():
    ud = user_dir()
    out = ["user folder: %s (persistent; plugin updates never touch it)" % ud]
    prefs = _active(_read(os.path.join(ud, "preferences.md")))
    out.append("## your preferences")
    out.append(prefs[:PREFS_CAP] if prefs else "(none yet)")
    out.append(edit_mode_line(prefs))
    fn = _bound_file()
    if fn:
        note = project_text(fn)
        out.append("## this project (%s)" % os.path.basename(fn))
        out.append(trunc(note, PROJECT_CAP) if note else "(no project note yet: record codes, loads, decisions with "
                   "memory {action:'save_project', section:'Assumptions'|'Loads'|'Decisions'|'Open questions', text})")
    wf = workflow_files()
    if wf:
        out.append("## your workflows (follow the matching one; read: query {scope:'docs', filter:'workflows/<name>'})")
        for f in wf[:40]:
            t = _read(f)
            out.append("- %s: %s" % (os.path.splitext(os.path.basename(f))[0], trunc(meta(t, "when") or "", 110)))
    if toolbox.on():
        out.append("## skills the user switched on (when one fits the request, read it before the work: query {scope:'docs', filter:'skills/<id>'})")
        out.append("- %s: %s" % (toolbox.ID, trunc(meta(_read(os.path.join(toolbox.skill(), "SKILL.md")), "description") or "", 400)))
    rules = _read(_p("rules.md")).strip()
    out.append("## rules (learned, user-approved)")
    out.append(rules or "(none)")
    out.append("## script library")
    out.append(lib_index(None, 40))
    groups = Counter(m.get("sig") for m in _mistakes())
    rec = [(s, n) for s, n in groups.most_common(5) if n >= 2 and s and s not in rules]
    if rec:
        out.append("## recurring mistakes not yet in rules")
        out += ["- %dx %s" % (n, s) for s, n in rec]
    return "\n".join(out)


# ------------------------------------------------------------------ project memory (phase M, 2026-12-03)
# One short note per model file: what THIS building is (codes, consequence class, materials, loads chosen, decisions,
# open questions). Global preferences say how the user works; the project note says what this project is.
PROJECT_CAP = 3000
PROJECT_SECTIONS = ("Assumptions", "Loads", "Decisions", "Open questions")


def project_path(model_file):
    """The note's file. Test suites (NEXTRA_NO_AUTOLOG) write theirs under memory/test-projects, never among the
    user's own projects."""
    import hashlib
    full = os.path.normcase(os.path.abspath(model_file))
    slug = re.sub(r"[^\w\-]+", "_", os.path.splitext(os.path.basename(model_file))[0])[:40] or "model"
    base = os.path.join(mem_dir(), "test-projects") if os.environ.get("NEXTRA_NO_AUTOLOG") else os.path.join(user_dir(), "projects")
    return os.path.join(base, "%s-%s.md" % (slug, hashlib.sha1(full.encode("utf-8")).hexdigest()[:8]))


def _bound_file():
    """The bound model's file, or None (unsaved model / not connected). Never raises."""
    try:
        from . import conn
        fn = conn.get().model.FileName
        if not fn or not os.path.isfile(fn):
            return None
        if STATE.get("new_over") == os.path.normcase(os.path.abspath(fn)):
            return None          # a NEW model that only carries an existing file's name (AxisVM's Model.axs): not that project
        return fn
    except Exception:
        return None


def _need_file():
    fn = _bound_file()
    if not fn:
        raise NxError("the model has no file yet (or AxisVM is not connected): a project note belongs to a saved model",
                      "save it first: edit {save:'C:/…/name.axs'}")
    return fn


def project_text(model_file):
    t = _read(project_path(model_file)).strip()
    return t


def project_save(model_file, section, text, replace=False):
    sec = next((x for x in PROJECT_SECTIONS if x.lower() == (section or "").strip().lower()), None)
    if not sec:
        raise NxError("section '%s' unknown" % section, "sections: " + " | ".join(PROJECT_SECTIONS))
    text = (text or "").strip()
    if not text:
        raise NxError("text is empty")
    path = project_path(model_file)
    cur = _read(path) or "# Project: %s\nmodel: %s\n" % (os.path.basename(model_file), model_file)
    parts = re.split(r"(?m)^## ", cur)
    head, secs = parts[0], {}
    order = []
    for part in parts[1:]:
        name, _, body = part.partition("\n")
        secs[name.strip()] = body.strip()
        order.append(name.strip())
    line = text if text.startswith("-") else "- " + text
    if sec == "Decisions" and not replace:
        line += " (%s)" % time.strftime("%Y-%m-%d")
    secs[sec] = line if replace or not secs.get(sec) else secs[sec] + "\n" + line
    if sec not in order:
        order.append(sec)
    order = [x for x in PROJECT_SECTIONS if x in order] + [x for x in order if x not in PROJECT_SECTIONS]
    new = head.rstrip() + "\n\n" + "\n\n".join("## %s\n%s" % (x, secs[x]) for x in order if secs.get(x)) + "\n"
    if len(new) > PROJECT_CAP:
        raise NxError("the project note would be %d chars (cap %d)" % (len(new), PROJECT_CAP),
                      "merge or shorten: memory {action:'save_project', section, text, replace:true}")
    return _write(path, new)


def project_follow(old_file, new_file):
    """Save-as: the note goes with the model (copied; the old file keeps its note too). Returns a line or ''."""
    try:
        if not old_file or os.path.normcase(os.path.abspath(old_file)) == os.path.normcase(os.path.abspath(new_file)):
            return ""
        src, dst = project_path(old_file), project_path(new_file)
        if os.path.isfile(src) and not os.path.isfile(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            t = _read(src).replace(old_file, new_file)
            with open(dst, "w", encoding="utf-8") as f:
                f.write(t)
            return "project note copied to the new file name"
    except Exception:
        pass
    return ""


def shorthand_on(prefs=None):
    """The user's choice (preference 'shorthand: on|off', default on): rely on the shorthand for model changes or not."""
    if prefs is None:
        prefs = _active(_read(os.path.join(user_dir(), "preferences.md")))
    m = re.search(r"(?im)^\s*[-*]?\s*shorthand\s*:\s*(\w+)", prefs or "")
    return not (m and m.group(1).lower() in ("off", "no", "false", "0"))


def edit_mode_line(prefs):
    if shorthand_on(prefs):
        return ("## model changes: shorthand ON (edit {ops}, one call = one undo step; grammar: query {scope:'docs', "
                "filter:'shorthand'}). The user can turn it off: save_pref 'shorthand: off'")
    return ("## model changes: shorthand OFF (the user's choice): change the model with run (Python, query {scope:'api'}) "
            "or library scripts, not edit {ops}, unless the user asks for it. Turn on again: save_pref 'shorthand: on'")


def compact():
    ms = _mistakes()
    out = ["mistakes.log: %d entries. Grouped (count · signature · latest fix):" % len(ms)]
    by = {}
    for m in ms:
        by.setdefault(m.get("sig"), []).append(m)
    for sig, items in sorted(by.items(), key=lambda kv: -len(kv[1]))[:25]:
        fix = items[-1].get("fix")
        out.append("- %dx [%s] %s%s" % (len(items), items[-1].get("kind"), sig, (" → " + trunc(fix, 120)) if fix else ""))
    out.append("current rules.md:\n" + (_read(_p("rules.md")).strip() or "(empty)"))
    out.append("Next: draft ≤ %d chars of short imperative rules (merge with the current ones), SHOW them to the user, and "
               "only after approval call memory {action:'set_rules', text}." % RULES_CAP)
    return "\n".join(out)


def run(a, r):
    action = (a.str("action", "list") or "list").lower()
    req = lambda k: a.str(k) or (_ for _ in ()).throw(NxError("'%s' is required for memory %s" % (k, action)))
    if action in ("list", "session"):
        r.line(session_text())
    elif action == "save_pref":
        r.line(save_pref(req("text")))
    elif action == "set_prefs":
        r.line(set_prefs(req("text")))
    elif action == "set_rules":
        t = req("text").strip() + "\n"
        if len(t) > RULES_CAP:
            raise NxError("rules would be %d chars (cap %d)" % (len(t), RULES_CAP), "merge similar rules")
        r.line(_write(_p("rules.md"), t))
    elif action == "log_mistake":
        autolog("manual", req("text"), a.str("fix"))
        STATE.pop("mem.lastsig", None)
        r.line("logged")
    elif action == "compact":
        r.line(compact())
    elif action == "project":
        fn = _need_file()
        note = project_text(fn)
        r.line(note or "no project note for %s yet. Sections: %s" % (os.path.basename(fn), " | ".join(PROJECT_SECTIONS)))
        r.line("file: %s" % project_path(fn))
    elif action == "save_project":
        r.line(project_save(_need_file(), req("section"), req("text"), a.bool("replace")))
    elif action == "save_workflow":
        r.line(save_workflow(req("name"), req("text"), a.str("when")))
    elif action == "save_script":
        r.line(lib_save(req("name"), req("code"), a.str("doc")))
    elif action in ("read_script", "read"):
        p = lib_find(req("name"))
        lines = _read(p).splitlines()
        r.line("%s (%d lines)" % (p, len(lines)))
        for i, l in enumerate(lines, 1):
            r.line("%4d| %s" % (i, l))
    elif action == "delete_script":
        p = lib_find(req("name"))
        if not os.path.abspath(p).lower().startswith(os.path.abspath(mem_dir()).lower()):
            raise NxError("only scripts in the AI's memory library can be deleted", p)
        os.remove(p)
        r.line("deleted " + p)
    elif action == "toolbox":            # the panel's switch (Settings > Skills)
        if a.has("on"):
            toolbox.switch(a.bool("on"))
        r.line(toolbox.state())
    else:
        raise NxError("memory action '%s' unknown" % action,
                      "list | save_pref | set_prefs | log_mistake | compact | set_rules | save_script | read_script | delete_script | save_workflow | project | save_project")


# moved in phase R; kept importable as memory.<name> for every caller
from .library import lib_dirs, lib_files, lib_summary, lib_index, lib_find, lib_save  # noqa: E402,F401
from .docs import skill_dir, docs, _task_words, context  # noqa: E402,F401
_MOVED = (lib_dirs, lib_files, lib_summary, lib_index, lib_find, lib_save, skill_dir, docs, _task_words, context)
