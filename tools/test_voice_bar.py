"""Run the whole add-on in a stand-in for WoW and walk through talking.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\test_voice_bar.py

The point of the voice bar is that you can keep playing, so this also checks
that nothing which takes the controller is ever shown while you talk, and that
the text box only has the keyboard while the app is typing.
"""
from __future__ import annotations

import sys
from pathlib import Path

from lupa import lua51 as lupa  # the version WoW uses

ADDON = Path(__file__).resolve().parent.parent / "Comunimate"

WOW = r"""
now, combat, instance, grouped, lockdown = 100, false, false, true, false
sent, printed, binds, focused, frames, timers = {}, {}, {}, nil, {}, {}
function GetTime() return now end
function InCombatLockdown() return combat end
function IsInInstance() return instance end
function IsInGroup(cat) return grouped and not cat end
function IsInRaid() return false end
LE_PARTY_CATEGORY_INSTANCE = 2
function wipe(t) for k in pairs(t) do t[k] = nil end return t end
unpack = unpack or table.unpack
C_Timer = { After = function(t, f) timers[#timers + 1] = { now + t, f } end }
C_ChatInfo = { SendChatMessage = function(m, k, _, t) sent[#sent + 1] = "api " .. k .. " " .. m end,
	InChatMessagingLockdown = function() return lockdown end }
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) printed[#printed + 1] = m end }
SlashCmdList, GameTooltip, ChatFontNormal = {}, {}, {}
function UnitClass() return "Mage", "MAGE" end
function UnitRace() return "Orc", "Orc" end
function UnitSex() return 2 end
function UnitName() return "Me" end
function UnitFactionGroup() return "Horde" end
function GetBindingKey() end
function CreateColor() return {} end
function GetNormalizedRealmName() return "" end
function IsControlKeyDown() return true end
IsShiftKeyDown = IsControlKeyDown
function IsAltKeyDown() return false end
function SetOverrideBinding(_, _, key, cmd) assert(not combat, "binding in combat") binds[key] = cmd end
function SetOverrideBindingClick(_, _, key, name) assert(not combat, "binding in combat") binds[key] = "CLICK " .. name end
function ClearOverrideBindings() assert(not combat, "binding in combat") end

local F = {}
local function new(kind, name, parent, template)
	local f = setmetatable({ kind = kind, name = name, parent = parent, scripts = {}, attr = {}, shown = true, text = "",
		secure = template and template:find("Secure") ~= nil }, F)
	if name then _G[name] = f end
	frames[#frames + 1] = f
	return f
end
local M = {}
F.__index = function(_, k)
	if M[k] then return M[k] end
	if type(k) == "string" and k:match("^%u") then return function() end end  -- any other widget method
end
function CreateFrame(kind, name, parent, template) return new(kind, name, parent, template) end
for _, m in ipairs({ "CreateTexture", "CreateFontString", "CreateLine", "CreateAnimationGroup", "CreateAnimation" }) do
	M[m] = function(self) return new(m, nil, self) end
end
function M:SetScript(k, fn) self.scripts[k] = fn end
function M:HookScript(k, fn) local old = self.scripts[k]; self.scripts[k] = function(...) if old then old(...) end fn(...) end end
function M:RegisterEvent(e) self.events = self.events or {}; self.events[e] = true end
function M:UnregisterEvent(e) if self.events then self.events[e] = nil end end
function M:IsVisible() return self.shown and (not self.parent or self.parent:IsVisible()) end
function M:IsShown() return self.shown end
function M:SetShown(v)
	v = v and true or false
	if v == self.shown then return end
	self.shown = v
	if not v and focused and not focused:IsVisible() then focused = nil end
	local fn = self.scripts[v and "OnShow" or "OnHide"]
	if fn then fn(self) end
end
function M:Show() self:SetShown(true) end
function M:Hide() self:SetShown(false) end
function M:SetFocus() if self:IsVisible() then focused = self end end
function M:ClearFocus() if focused == self then focused = nil end end
function M:GetText() return self.text end
function M:SetText(t) self.text = t or ""; if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self) end end
function M:Insert(t) self:SetText(self.text .. t) end
function M:GetCursorPosition() return #self.text end
function M:GetStringHeight() return 14 end
function M:SetValue(v) self.value = v; if self.scripts.OnValueChanged then self.scripts.OnValueChanged(self, v) end end
function M:GetValue() return self.value or 0 end
function M:GetWidth() return 100 end
function M:GetFrameLevel() return 1 end
function M:IsPlaying() return self.playing end
function M:Play() self.playing = true end
function M:Stop() self.playing = false end
function M:SetAttribute(k, v) assert(not (combat and self.secure), "secure attribute in combat") self.attr[k] = v end
function M:GetAttribute(k) return self.attr[k] end
function M:EnableGamePadButton(v) self.pad = v end
function M:EnableGamePadStick(v) self.stick = v end
function M:SetPropagateKeyboardInput(v) assert(not combat, "propagate in combat") self.pass = v end
function M:GetPropagateKeyboardInput() return self.pass end
UIParent = new("Frame", "UIParent")

function fire(event, ...)
	for i = 1, #frames do
		local f = frames[i]
		if f.events and f.events[event] and f.scripts.OnEvent then f.scripts.OnEvent(f, event, ...) end
	end
end
function wait(seconds)
	for _ = 1, math.ceil(seconds / 0.05) do
		now = now + 0.05
		local due = timers; timers = {}
		for _, t in ipairs(due) do if t[1] <= now then t[2]() else timers[#timers + 1] = t end end
		for i = 1, #frames do
			local f = frames[i]
			if f.scripts.OnUpdate and f:IsVisible() then f.scripts.OnUpdate(f, 0.05) end
		end
	end
end
-- Is anything on screen that keeps the controller from the game?
function controllerTaken()
	for _, f in ipairs(frames) do
		if (f.stick or f.pad) and not f.pass and f:IsVisible() then return true end
	end
	return false
end
-- The app pressing one of its key combos.
function key(combo)
	if focused then
		if focused.scripts.OnKeyDown then focused.scripts.OnKeyDown(focused, combo:match("[^%-]+$")) end
		return
	end
	local b = binds[combo]
	if not b then return end
	local name = b:match("^CLICK (.+)")
	if name then
		local f = _G[name]
		if f.attr.macrotext then sent[#sent + 1] = "secure " .. f.attr.macrotext end
		f.scripts.PostClick(f)
	else
		local signal = b:match("^COMUNIMATE_VOICE_(%u+)$")
		Comunimate_Voice(signal:lower())
	end
end
function typed(t) if focused then focused:Insert(t) else lost = (lost or "") .. t end end
"""

START, STOP, TEXT, DONE, SEND = (f"CTRL-SHIFT-F{n}" for n in (10, 11, 9, 12, 8))


class Game:
    def __init__(self, **db):
        self.lua = lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        lua.execute(WOW)
        self.g = lua.globals()
        self.g.ComunimateDB = lua.table_from(db)
        self.ns = lua.table()
        load = lua.eval("function(src, name) return assert(loadstring(src, name)) end")
        for line in (ADDON / "Comunimate.toc").read_text(encoding="utf-8").splitlines():
            if line.strip().endswith(".lua"):
                load((ADDON / line.strip()).read_text(encoding="utf-8"), "@" + line.strip())("Comunimate", self.ns)
        self.g.fire("ADDON_LOADED", "Comunimate")
        self.g.fire("PLAYER_LOGIN")
        self.taken = False
        self.step(0.6)

    def step(self, seconds):
        self.g.wait(seconds)
        self.taken = self.taken or self.g.controllerTaken()

    def key(self, *combos):
        for c in combos:
            self.g.key(c)
            self.step(0.05)

    def say(self, words, stop=True):
        self.key(START)
        self.step(1)
        self.key(STOP, TEXT)
        self.g.typed(words + " ")
        self.key(DONE)

    def combat(self, on):
        if on:
            self.g.fire("PLAYER_REGEN_DISABLED")
        self.g.combat = on
        if not on:
            self.g.fire("PLAYER_REGEN_ENABLED")

    sent = property(lambda self: list(self.g.sent.values()))
    bar = property(lambda self: self.ns.Voice.bar.IsVisible(self.ns.Voice.bar))
    words = property(lambda self: self.ns.Voice.input.text)
    hint = property(lambda self: self.ns.Voice.hint.text)
    label = property(lambda self: self.ns.Voice.label.text)


bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"   {detail}"))


for fight in (False, True):
    where = "in combat" if fight else "out of combat"
    g = Game()
    g.combat(fight)
    g.key(START)
    check(f"{where}: bar listens and pulses", g.bar and "Listening" in g.label and g.ns.Voice.pulse.playing)
    check(f"{where}: keyboard keys stay with the game while listening", g.g.focused is None)
    g.step(3)
    g.key(STOP)
    check(f"{where}: pulse stops, writing", "Writing" in g.label and not g.ns.Voice.pulse.playing)
    g.key(TEXT)
    g.g.typed("I need heals ")
    g.key(DONE)
    check(f"{where}: words on the bar, keyboard back to the game", "I need heals" in g.label and g.g.focused is None)
    check(f"{where}: hint says where it goes", "Party" in g.hint, g.hint)
    g.key(SEND)
    want = ["api PARTY I need heals "] if fight else ["secure /p I need heals "]
    check(f"{where}: a tap sends it once", g.sent == want, g.sent)
    check(f"{where}: bar gone after sending", not g.bar)
    g.say("Second one")
    g.key(SEND)
    check(f"{where}: next message is the new one", len(g.sent) == 2 and g.sent[1].endswith("Second one "), g.sent)
    check(f"{where}: controller never taken", not g.taken)

g = Game()
g.say("Pull now")
g.combat(True)
g.key(SEND)
check("words said before a fight, sent during it: once", g.sent == ["api PARTY Pull now "], g.sent)

g = Game()
g.combat(True)
g.say("Nice")
g.combat(False)
g.key(SEND)
check("words said in a fight, sent after it: once", g.sent == ["secure /p Nice "], g.sent)

g = Game()
g.say("One")
g.say("two")
g.key(SEND)
check("hold adds more", g.sent == ["secure /p One two "], g.sent)

g = Game()
g.say("Forget it")
g.step(21)
check("unsent words go away", not g.bar and g.words == "")

g = Game()
g.key(START, STOP, DONE)
check("nothing heard: bar goes away", not g.bar)

g = Game()
g.key(START, STOP, TEXT)
g.step(2)
check("app dies while typing: keyboard is let go", g.g.focused is None)

g = Game()
g.combat(True)
g.g.lockdown = True
g.say("Boss fight")
g.key(SEND)
check("boss fight: not sent, says why, words kept", g.sent == [] and "blocks" in g.hint and "Boss fight" in g.words, g.hint)
g.g.lockdown = False
g.say("Later")
g.key(SEND)
check("after that, a new message starts clean", g.sent == ["api PARTY Later "], g.sent)

g = Game()
g.say("Fix this")
g.ns.Keyboard.Show(g.ns.Keyboard)
check("opening the keyboard takes the words along", g.ns.Keyboard.input.text == "Fix this " and not g.bar)
g.say("please")
check("talking with the keyboard open types there", g.ns.Keyboard.input.text == "Fix this please ", g.ns.Keyboard.input.text)

g = Game(voiceShowsKeyboard=True, migrated10=True)
g.combat(True)
g.key(START)
check("'show the keyboard' uses the bar in combat", g.bar and not g.taken)

g = Game()
g.ns.Voice.OnTalkButton(g.ns.Voice)
g.step(1)
check("no app: says so", "isn't running" in g.label)

g = Game()
g.key(START)
g.ns.Voice.OnTalkButton(g.ns.Voice)
g.key(STOP)
g.ns.Voice.OnTalkButton(g.ns.Voice)
g.step(1)
check("app answers: no false alarm", "isn't running" not in g.label)

g = Game()
g.ns.Options.Show(g.ns.Options)
for i in range(1, len(g.ns.Options.pages) + 1):
    g.ns.Options.SelectPage(g.ns.Options, i)
check("settings window opens on every page", True)
sys.exit(1 if bad else 0)
