"""Test what happens when the app or the add-on is outdated. No WoW, no internet.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\test_updates.py
"""
from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "ComunimateVoice"), str(ROOT / "tools")]
import addon_installer  # noqa: E402
import comunimate_voice as cv  # noqa: E402
import helper  # noqa: E402
import updates  # noqa: E402
from lupa import lua51 as lupa  # noqa: E402

bad = 0
cv.log = lambda msg: None


def check(name, ok, got=""):
    global bad
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"   {got}"))


NOTES = """## Big one
- \u26a1 **It's faster.** Much "faster" than | before.
* Plain sentence one. And two.
- **See [the wiki](https://example.com/x)** for more
- back\\slash and `code`
"""
HOPE = ["It's faster", "Plain sentence one", "See the wiki", "backslash and code"]

# ---- the pieces ----
toc = addon_installer.addon_version(ROOT / "Comunimate")
news = (ROOT / "Comunimate/News.lua").read_text(encoding="utf-8")
check("app, add-on and news have the same version", toc == helper.VERSION == re.search(r'\{ "([\d.]+)",', news)[1], (toc, helper.VERSION))
check("0.14.0 < 0.14.1 < 0.100.0", updates.newer("0.14.1", "0.14.0") and updates.newer("v0.100.0", "0.14.1"))
check("same version isn't newer", not updates.newer("0.14.0", "0.14.0") and not updates.newer(None, "0.1"))
check("release notes become short bullets", updates.boosts(NOTES) == HOPE, updates.boosts(NOTES))
check("at most five", len(updates.boosts("- a\n" * 20)) == 5)


def note(text):
    ns = (lua := lupa.LuaRuntime()).table()
    lua.eval("function(s, ns) assert(loadstring(s))('Comunimate', ns) end")(text, ns)
    return ns.app


app = note(updates.app_info("0.14.0", "0.15.0", HOPE))
check("the note loads in WoW's Lua", app.version == "0.14.0" and app.latest == "0.15.0" and list(app.news.values()) == HOPE)
check("nothing newer: no news", note(updates.app_info("0.14.0", "0.14.0", HOPE)).latest is None)

# ---- never put an old add-on over a newer one ----
tmp = Path(tempfile.mkdtemp())
flavor = tmp / "_forever_"
target = flavor / "Interface/AddOns/Comunimate"
source = tmp / "bundle"
source.mkdir()
(source / "AppInfo.lua").write_text("local _, ns = ...\nns.app = nil\n")
addon_installer.find_flavor_dirs = lambda exes=None: [flavor]
addon_installer.bundled_addon_dir = lambda: source


def versions(ours, theirs):
    (source / "Comunimate.toc").write_text(f"## Version: {ours}\n")
    if theirs:
        target.mkdir(parents=True, exist_ok=True)
        (target / "Comunimate.toc").write_text(f"## Version: {theirs}\n")


for ours, theirs, force, want, after in (("0.14.0", None, False, "installed", "0.14.0"), ("0.14.0", "0.13.0", False, "updated", "0.14.0"),
                                         ("0.14.0", "0.14.0", False, "current", "0.14.0"), ("0.14.0", "0.15.0", False, "newer", "0.15.0"),
                                         ("0.14.0", "0.15.0", True, "newer", "0.15.0")):
    versions(ours, theirs)
    got = addon_installer.install(force=force)[0][1]
    check(f"app {ours}, add-on {theirs}{', reinstall' if force else ''}: {want}",
          got == want and addon_installer.addon_version(target) == after, got)


# ---- the app ----
class Icon:
    def update_menu(self): pass


def app_with(latest):
    h = helper.Helper.__new__(helper.Helper)
    h.cfg, h.latest, h.news, h.checked_updates = dict(cv.DEFAULT_CONFIG), None, [], None
    h.told, h.addon_dirs, h.game_exes, h.game_running, h.icon, h.said = set(), [], [], False, Icon(), []
    h.notify = h.said.append
    h.asked = 0

    def look():
        h.asked += 1
        if latest is None:
            raise OSError("no internet")
        return latest, HOPE
    updates.look = look
    h.check_updates()
    h.install_addon(quiet=True)
    return h


versions(helper.VERSION, helper.VERSION)
h = app_with("99.0.0")
check("app: tells you a new version is out, once", len(h.said) == 1 and "99.0.0" in h.said[0] and HOPE[0] in h.said[0], h.said)
check("app: leaves the note", note((target / "AppInfo.lua").read_text()).latest == "99.0.0")
h.check_updates()
check("app: doesn't ask again right away", h.asked == 1)
(target / "AppInfo.lua").write_text("blank")
h.tell_addon()
check("app: puts the note back after a CurseForge update", "99.0.0" in (target / "AppInfo.lua").read_text())
check("app: up to date, says nothing", app_with(helper.VERSION).said == [])
check("app: no internet, says nothing", app_with(None).said == [])
versions(helper.VERSION, "98.0.0")
h = app_with(helper.VERSION)
check("app: older than the add-on", len(h.said) == 1 and "newer than this app" in h.said[0], h.said)
(target / "AppInfo.lua").unlink()
h.tell_addon()
check("app: leaves older add-ons without the file alone", not (target / "AppInfo.lua").exists())

# ---- the add-on ----
bar = SimpleNamespace(__file__=str(ROOT / "tools/test_voice_bar.py"), __name__="bar")
code = Path(bar.__file__).read_text(encoding="utf-8")
exec(code[:code.index("\ng = Game()")], bar.__dict__)  # its stand-in for WoW, without its tests


def login(app=None, reload=False, signal=False, **db):
    g = bar.Game(**db)
    if app:
        g.ns.app = g.lua.eval("function(s) local ns = {} assert(loadstring(s))('', ns) return ns.app end")(app)
    g.g.fire("PLAYER_ENTERING_WORLD", not reload, reload)
    g.step(7)
    if signal:
        g.key(bar.START)
        g.key(bar.CANCEL)
        g.key(bar.START)
    return g, "\n".join(str(v) for v in g.g.printed.values())


same = updates.app_info(toc, None, [])
_, said = login(same, seenVersion="0.13.0")
check("add-on: just updated, lists what's new", "What's new" in said and said.count("\u2022") == 5 and "older" not in said, said)
_, said = login(same, seenVersion=toc)
check("add-on: next login, quiet", "What's new" not in said and "\u2022" not in said, said)
_, said = login(same, mascotRace="Orc")
check("add-on: updated from a version that didn't keep track", "What's new" in said, said)
g = bar.Game()
g.ns.freshInstall = True
g.g.fire("PLAYER_ENTERING_WORLD", True, False)
g.step(7)
check("add-on: brand new player, no list", not any("What's new" in str(v) for v in g.g.printed.values()))
g, said = login(updates.app_info(toc, "99.0.0", HOPE), seenVersion=toc)
check("add-on: a new version is out, with its boosts", "99.0.0 is out" in said and HOPE[0] in said and "/cm update" in said, said)
_, said = login(updates.app_info(toc, "99.0.0", HOPE), seenVersion=toc, toldAbout="99.0.0")
check("add-on: after that, just a line", "99.0.0 is out" in said and HOPE[0] not in said, said)
_, said = login(updates.app_info(toc, "99.0.0", HOPE), reload=True, seenVersion=toc)
check("add-on: not at every /reload", "99.0.0" not in said, said)
_, said = login(updates.app_info("0.13.0", None, []), seenVersion=toc)
check("add-on: old app, with what you're missing", "(0.13.0) is older" in said and "One tap sends" in said and "5x" not in said, said)
_, said = login(None, seenVersion=toc, signal=True)
check("add-on: an app too old to say so, once", said.count("is older") == 1 and "5x" in said, said)
_, said = login(None, seenVersion=toc)
check("add-on: no app at all (keyboard only), quiet", "older" not in said, said)
g = bar.Game()
g.lua.execute('SlashCmdList.COMUNIMATE("update")')
check("add-on: /cm update opens About", g.ns.Options.pageIndex == 12 and g.ns.Options.frame.shown, g.ns.Options.pageIndex)

sys.exit(1 if bad else 0)
