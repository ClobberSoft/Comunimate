"""Test the L1 + R1 + D-Down detection with simulated button sequences.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\test_combo.py [add-on folder]

Runs the add-on's real Lua inside Python (lupa) with a stand-in for WoW's
controller. A "menu" step means a game menu holds the controller, so the
add-on hears nothing, which is what happens with bags and crafting.
"""
from __future__ import annotations

import sys
from pathlib import Path

import lupa

ADDON = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "Comunimate"

STUBS = """
now, real, opened, combat = 100, {}, 0, false
local ORDER = { "PADLSHOULDER", "PADRSHOULDER", "PADDDOWN", "PADDUP", "PAD2" }
function GetTime() return now end
function InCombatLockdown() return combat end
function wipe(t) for k in pairs(t) do t[k] = nil end end
C_Timer = { After = function(_, f) f() end }
function CreateFrame()
	local f = { scripts = {} }
	function f:SetScript(k, fn) self.scripts[k] = fn end
	function f:SetPropagateKeyboardInput(v) self.pass = v end
	function f:GetPropagateKeyboardInput() return self.pass end
	for _, m in ipairs({ "SetSize", "SetPoint", "RegisterEvent", "EnableGamePadButton" }) do f[m] = function() end end
	return f
end
function setapi(mode)
	C_GamePad, IsKeyDown = nil, nil
	if mode == "state" then
		C_GamePad = {
			ButtonBindingToIndex = function(b) for i, n in ipairs(ORDER) do if n == b then return i - 1 end end end,
			GetDeviceMappedState = function()
				local s = { buttons = {} }
				for i, n in ipairs(ORDER) do s.buttons[i] = real[n] == true end
				return s
			end,
		}
	elseif mode == "keydown" then
		IsKeyDown = function(b) return real[b] == true end
	end
end
"""

L, R, DOWN, CIRCLE = "PADLSHOULDER", "PADRSHOULDER", "PADDDOWN", "PAD2"
# (name, steps, should the keyboard open?)  steps: +b press, -b release, "menu", "world", seconds
CASES = [
    ("chat combo", ["+" + L, "+" + R, "+" + DOWN], True),
    ("chat combo, slowly", ["+" + L, 1, "+" + R, 1, "+" + DOWN], True),
    ("D-Down alone", ["+" + DOWN], False),
    ("L1 + D-Down", ["+" + L, "+" + DOWN], False),
    ("combo released, then D-Down", ["+" + L, "+" + R, "-" + L, "-" + R, "+" + DOWN], False),
    ("backpack (L1+R1+Circle), then D-Down in it",
     ["+" + L, "+" + R, "+" + CIRCLE, "menu", "-" + CIRCLE, "-" + L, "-" + R, 5, "world", "+" + DOWN], False),
    ("backpack, D-Down right away",
     ["+" + L, "+" + R, "+" + CIRCLE, "menu", "-" + CIRCLE, "-" + L, "-" + R, 0.3, "world", "+" + DOWN], False),
    ("backpack closed, real combo later",
     ["+" + L, "+" + R, "+" + CIRCLE, "menu", "-" + CIRCLE, "-" + L, "-" + R, 5, "world",
      "+" + L, "+" + R, "+" + DOWN], True),
]


def run(mode, steps):
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(STUBS)
    ns = lua.table()
    ns.db = lua.eval("{ takeOverChatCombo = true, bindings = {}, controller = 'PLAYSTATION' }")
    load = lua.eval("function(src, name) return load(src, name) end")
    for name in ("Controllers.lua", "Swipe.lua", "Keyboard.lua"):
        load((ADDON / name).read_text(encoding="utf-8"), "@" + name)("Comunimate", ns)
    g = lua.globals()
    g.setapi(mode)
    lua.eval("function(KB) KB.IsShown = function() return false end; KB.Show = function() opened = opened + 1 end end")(
        ns.Keyboard)
    ns.Keyboard.BuildComboWatcher(ns.Keyboard)
    w = ns.Keyboard.watcher
    hears = True
    for s in steps:
        if isinstance(s, (int, float)):
            g.now += s
        elif s in ("menu", "world"):
            hears = s == "world"
        else:
            b, down = s[1:], s[0] == "+"
            g.real[b] = down or None
            if hears:
                w.scripts["OnGamePadButtonDown" if down else "OnGamePadButtonUp"](w, b)
    return g.opened > 0


bad = 0
for mode in ("state", "keydown"):
    for name, steps, want in CASES:
        got = run(mode, steps)
        ok = got == want
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} [{mode}] {name}: {'opens' if got else 'stays closed'}")
sys.exit(1 if bad else 0)
