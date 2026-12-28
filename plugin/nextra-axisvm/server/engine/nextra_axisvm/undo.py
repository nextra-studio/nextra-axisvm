"""Checkpoints on top of AxisVM's own undo stack.

Every edit/run is wrapped as: snapshot → model.SaveUndo('Nextra cN …') → BeginUpdate … EndUpdate → snapshot. That is one
AxisVM undo step (the user can also press Ctrl+Z in AxisVM). `undo` calls model.Undo() once per checkpoint, newest first,
and verifies after each step that the model matches the snapshot taken before that checkpoint. If the model changed
after the last checkpoint (a manual edit in AxisVM sits on top of the stack), it refuses unless force:true.
An analysis empties AxisVM's undo stack (measured on AxisVM 27, 2026-12-24: Undo returns and changes nothing). Changes made
after the analysis can still be undone; older ones cannot, and the reply says so.

The checkpoint list belongs to the AxisVM instance, not to one worker: it is kept in
%APPDATA%/NextraAxisVM/instances/checkpoints-<pid>.json, so the Nexiy panel can undo what a CLI run (its own bridge and
worker) changed, and an AI app can undo the panel's changes.
"""
import contextlib
import json
import os

from .core import STATE, NxError
from .modeldata import Snapshot, delta


GONE = "an analysis ran after this change, and AxisVM clears its undo steps when it analyses"
BACK = "tell the user; make the opposite change with edit, or open an earlier saved file"


def _file():
    from . import conn
    pid = getattr(conn._session, "pid", 0) if conn._session is not None else 0
    return os.path.join(conn.INSTANCES, "checkpoints-%s.json" % pid) if pid else None


def _cps():
    """The bound instance's checkpoints, re-read when another worker wrote them."""
    f = _file()
    if f:
        try:
            mt = os.path.getmtime(f)
        except OSError:
            mt = None
        seen = STATE.get("cp_file")
        if seen is None or seen[0] != f or (mt is not None and seen[1] != mt):
            d = {}
            if mt is not None:
                try:
                    with open(f, encoding="utf-8") as fh:
                        d = json.load(fh)
                except (OSError, ValueError):
                    d = {}
            if seen is not None and seen[0] != f:
                STATE["cp_counter"] = 0          # another instance: its own numbering
            STATE["checkpoints"] = d.get("checkpoints", [])
            STATE["cp_counter"] = max(STATE.get("cp_counter", 0), int(d.get("counter", 0)))
            STATE["cp_file"] = (f, mt)
    return STATE.setdefault("checkpoints", [])


def _save():
    f = _file()
    if not f:
        return
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        tmp = f + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"counter": STATE.get("cp_counter", 0), "checkpoints": STATE.get("checkpoints", [])}, fh)
        os.replace(tmp, f)
        STATE["cp_file"] = (f, os.path.getmtime(f))
    except OSError:
        pass


def reset():
    """Model replaced (open/new): old checkpoints no longer apply."""
    _cps()
    STATE["checkpoints"] = []
    _save()


def analysed():
    """An analysis ran: mark existing checkpoints (it empties AxisVM's undo stack)."""
    for c in _cps():
        c["analysed"] = True
    _save()


@contextlib.contextmanager
def step(s, label, r, quiet=False, report=True, drag=None):
    """drag: a slider in the hand writes many times under one name. Its first write saves the undo step, the next ones go into
    the same one, as long as nobody else changed the model in between. A write that fails takes the whole drag back."""
    m = s.model
    before = Snapshot(m, loads=False)
    cps = _cps()                            # the instance's numbering, also when another worker added checkpoints
    last = cps[-1] if drag and cps else None
    if last and (last.get("drag") != drag or last.get("analysed") or last["after"] != before.signature()):
        last = None
    if last:
        cid = last["id"]
    else:
        n = STATE.get("cp_counter", 0) + 1
        STATE["cp_counter"] = n
        cid = "c%d" % n
        m.SaveUndo("%s %s" % (label, cid))
    STATE["before"] = before                # the caller's first look at the model: reading it twice costs time
    m.BeginUpdate()
    failed = False
    try:
        yield cid
    except BaseException:
        failed = True
        raise
    finally:
        try:
            m.EndUpdate()
        except Exception:
            pass
        if failed:
            try:
                m.Undo()            # atomic / crash: back to the state before this step
                if last:
                    _cps().remove(last)
                    _save()
                r.line("reverted (AxisVM undo)")
            except Exception:
                r.line("WARNING: could not revert; check the model or press Ctrl+Z in AxisVM")
        else:
            try:
                m.Refresh()
            except Exception:
                pass
    after = Snapshot(m, loads=False)
    if last:
        last["after"] = after.signature()
        last["empty"] = last["after"] == last["before"]
        _save()
        STATE["snap"] = after
        return
    if after.signature() == before.signature():
        # nothing changed: drop the undo point by not recording a checkpoint (AxisVM keeps an empty undo entry)
        _cps().append({"id": cid, "label": label, "before": before.signature(), "after": after.signature(), "empty": True, "drag": drag})
        _save()
        if report and not quiet:
            r.line("no change in geometry, elements, supports or loads (releases, stiffness, beta and links are not tracked)")
        return
    _cps().append({"id": cid, "label": label, "before": before.signature(), "after": after.signature(), "drag": drag})
    _save()
    STATE["snap"] = after
    if report:
        d = delta(before, after)
        if d:
            r.line("model delta:")
            for x in d:
                r.line("  " + x)
        r.line("checkpoint %s (undo {checkpoint:'%s'} or Ctrl+Z in AxisVM)" % (cid, cid))


def run(a, r):
    from . import conn
    s = conn.get()
    m = s.model
    cps = _cps()
    if a.bool("list") or not (a.has("checkpoint") or a.has("steps")):
        if not cps:
            r.line("no checkpoints in this session")
        for c in cps:
            r.line("%s %s%s" % (c["id"], c["label"], " (no change)" if c.get("empty") else ""))
        return
    if a.has("checkpoint"):
        cid = a.str("checkpoint")
        idx = next((i for i, c in enumerate(cps) if c["id"] == cid), None)
        if idx is None:
            raise NxError("checkpoint %s not found" % cid, "undo {list:true}")
        todo = cps[idx:]
    else:
        n = a.int("steps", 1)
        if n < 1:
            raise NxError("steps must be ≥ 1", "undo {steps:1} · undo {checkpoint:'c3'} · undo {list:true}")
        todo = cps[-n:]
    if not todo:
        raise NxError("no checkpoints to undo in this session", "undo {list:true}")
    cur = Snapshot(m, loads=False).signature()
    if cur != todo[-1]["after"] and not a.bool("force"):
        raise NxError("the model changed after checkpoint %s (edited in AxisVM?)" % todo[-1]["id"],
                      "undo would first revert those manual changes. Ask the user; then undo {…, force:true}, or Ctrl+Z in AxisVM")
    done = 0
    for c in reversed(todo):
        m.Undo()
        now = Snapshot(m, loads=False).signature()
        ok = now == c["before"]
        if not ok and now == cur and not c.get("empty"):        # AxisVM had nothing left to undo
            why = "%s was not undone, this change is still in the model: %s" % (c["id"], GONE if c.get("analysed") else
                                                                    "AxisVM has no undo step left (an analysis or opening a file clears them)")
            if not done:
                raise NxError(why, BACK)
            r.line(why)
            r.line("hint: " + BACK)
            break
        cur = now
        done += 1
        r.line("%s: %s %s" % (c["id"], "reverted" if ok else "undo applied, but the model differs from the snapshot", c["label"]))
        cps.remove(c)
        _save()
    if any(c.get("empty") or c.get("analysed") for c in todo):
        r.line("note: only geometry, elements, supports, loads, cases and catalog entries are compared. Changes the "
               "snapshot cannot see (releases, stiffness, beta, links) or made before an analysis may not be undone: "
               "check them (query level:'detail') before relying on this undo")
    try:
        m.Refresh()
    except Exception:
        pass
