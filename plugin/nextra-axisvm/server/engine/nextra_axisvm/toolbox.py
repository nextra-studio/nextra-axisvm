"""The switch for Nextra Toolbox for AxisVM (Settings > Skills), a separate program with its own installer. Switched on, its
guides, workflow and script are read straight from its own folder, so they always belong to the installed version."""
import glob
import json
import os

from .core import APPDIR, NxError, cfg

ID, NAME, MARKER = "nextra-axisvm-toolbox", "Nextra Toolbox for AxisVM", "installed by Nextra Toolbox for AxisVM"
RHINO_ONLY = "axisvm_rhino.py"


def folder():
    return cfg("toolbox_dir") or os.path.join(os.environ.get("LOCALAPPDATA") or APPDIR, "NextraToolbox", "assistant")


def _flag():
    return os.path.join(APPDIR, "toolbox.txt")


def _text(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            return f.read()
    except OSError:
        return ""


def version():
    """The installed version; None when the toolbox is not here (or is older than its info.json)."""
    try:
        v = json.loads(_text(os.path.join(folder(), "info.json")))["version"]
    except (ValueError, KeyError, TypeError):
        return None
    return v if os.path.isfile(os.path.join(folder(), ID + ".exe")) and os.path.isfile(os.path.join(skill(), "SKILL.md")) else None


def skill():
    return os.path.join(folder(), "skill", ID)


def wanted():
    return _text(_flag()).strip().lower() == "on"


def on():
    return wanted() and version() is not None


def switch(yes):
    if yes and version() is None:
        raise NxError(NAME + " is not installed, or older than 1.1.0", "https://nextra.studio/tools/axisvm-toolbox")
    os.makedirs(APPDIR, exist_ok=True)
    with open(_flag(), "w", encoding="utf-8") as f:
        f.write("on" if yes else "off")


def state():
    return json.dumps({"installed": version() is not None, "version": version(), "on": wanted()})


def files(sub, pattern):
    """Its files of one kind while the switch is on."""
    return [f for f in sorted(glob.glob(os.path.join(folder(), sub, pattern))) if os.path.basename(f) != RHINO_ONLY] if on() else []


def pages():
    """(file, name in query docs) of its guides while the switch is on."""
    return [(f, "skills/%s/%s" % (ID, os.path.relpath(f, skill()).replace("\\", "/")))
            for f in sorted(glob.glob(os.path.join(skill(), "**", "*.md"), recursive=True))] if on() else []


def copy_of(f):
    """A copy its installer puts into the user folder for versions without this switch: here the switch decides."""
    return os.path.basename(f).lower() in ("axisvm_toolbox.py", "axisvm-toolbox.md") and MARKER in _text(f)
