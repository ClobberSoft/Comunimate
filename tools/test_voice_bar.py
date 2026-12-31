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
function strsplit(sep, s) local out = {} for w in s:gmatch("[^" .. sep .. "]+") do out[#out + 1] = w end return unpack(out) end
function GetTime() return now end
function InCombatLockdown() return combat end
function IsInInstance() return instance end
function IsInGroup(cat) return grouped and cat ~= 2 end
function IsInRaid() return false end
function IsInGuild() return true end
function GetChannelList() return 1, "General - Elwynn Forest", false end
LE_PARTY_CATEGORY_HOME, LE_PARTY_CATEGORY_INSTANCE = 1, 2
buzz = 0
C_BattleNet = { GetAccountInfoByID = function(id) return { battleTag = "Buddy#1234", accountName = "?" } end,
	SendWhisper = function(id, m) sent[#sent + 1] = "bnet " .. id .. " " .. m end }
C_GamePad = { SetVibration = function() buzz = buzz + 1 end, StopVibration = function() end }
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
owners = {}
function SetOverrideBinding(o, _, key, cmd) assert(not combat, "binding in combat") binds[key] = cmd; owners[key] = o end
function SetOverrideBindingClick(_, _, key, name) assert(not combat, "binding in combat") binds[key] = "CLICK " .. name end
function ClearOverrideBindings(o)
	assert(not combat, "binding in combat")
	for k, who in pairs(owners) do if who == o then binds[k] = nil; owners[k] = nil end end
end
-- Our listener hears a press first; what it lets through reaches the bindings.
function pad(button)
	now = now + 0.01
	local l = ComunimateVoicePad
	if l and l.pad then
		l.scripts.OnGamePadButtonDown(l, button)
		if not l.pass then return true end
	end
	local turn = (binds[button] or ""):match("COMUNIMATE_DIAL_(%u+)")
	if turn then Comunimate_Dial(turn == "UP" and -1 or turn == "DOWN" and 1 or turn:lower()) end
	return turn ~= nil
end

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
function M:SetTexture(p) self.tex = p end
function M:GetText() return self.text end
function M:SetText(t) self.text = t or ""; if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self) end end
function M:Insert(t) self:SetText(self.text .. t) end
function M:GetCursorPosition() return #self.text end
function M:GetStringHeight() return 14 end
function M:SetValue(v) self.value = v; if self.scripts.OnValueChanged then self.scripts.OnValueChanged(self, v) end end
function M:GetValue() return self.value or 0 end
function M:SetSize(w, h) self.w, self.h = w, h end
function M:SetHeight(h) self.h = h end
function M:SetWidth(w) self.w = w end
function M:GetWidth() return self.w or 100 end
function M:GetHeight() return self.h or 100 end
function M:GetEffectiveScale() return 0.8 end
function M:GetLeft() return 500 end
function M:GetBottom() return 240 end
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
UIParent.w, UIParent.h = 1600, 900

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
function GetCurrentKeyBoardFocus() return focused end
-- WoW's own chat box, open on a reply.
function openReply()
	local box = chatBox or CreateFrame("EditBox")
	chatBox = box
	box:SetScript("OnEnterPressed", function() sent[#sent + 1] = "chat box: " .. box.text; box.text = ""; focused = nil end)
	focused = box
end
-- The app pressing one of its key combos.
function key(combo)
	if focused then
		local box, k = focused, combo:match("[^%-]+$")
		if box.scripts.OnKeyDown then box.scripts.OnKeyDown(box, k) end
		if k == "ENTER" and box.scripts.OnEnterPressed then box.scripts.OnEnterPressed(box) end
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

START, STOP, TEXT, DONE, SEND, CANCEL = (f"CTRL-SHIFT-{k}" for k in ("F10", "F11", "F9", "F12", "ENTER", "F7"))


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
    printed = property(lambda self: list(self.g.printed.values()))
    bar = property(lambda self: self.ns.Voice.bar.IsVisible(self.ns.Voice.bar))
    words = property(lambda self: self.ns.Voice.input.text)
    hint = property(lambda self: self.ns.Voice.hint.text)
    prompts = property(lambda self: self.ns.Focus.prompts.shown and self.ns.Focus.prompts.says or "")
    badge = property(lambda self: self.ns.Focus.badge.IsVisible(self.ns.Focus.badge))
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
    check(f"{where}: bar listens and pulses", g.bar and g.ns.Voice.wave.shown and g.ns.Voice.glow.shown and g.ns.Voice.pulse.playing)
    check(f"{where}: keyboard keys stay with the game while listening", g.g.focused is None)
    g.step(3)
    g.key(STOP)
    check(f"{where}: pulse stops, writing", "Writing" in g.label and not g.ns.Voice.pulse.playing)
    g.key(TEXT)
    g.g.typed("I need heals ")
    g.key(DONE)
    check(f"{where}: words on the bar, keyboard back to the game", "I need heals" in g.label and g.g.focused is None)
    check(f"{where}: hint says where it goes", ("Send" in g.prompts) if not fight else "Party" in g.hint, (g.hint, g.prompts))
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

for fight in (False, True):
    where = "in combat" if fight else "out of combat"
    g = Game(cancelButton="PADBACK")
    g.combat(fight)
    g.key(START)
    check(f"cancel {where}: button borrowed only out of combat", (g.g.binds["PADBACK"] is not None) != fight)
    g.key(CANCEL)
    check(f"cancel {where}: bar gone while listening", not g.bar)
    g.say("Oops")
    g.key(CANCEL)
    check(f"cancel {where}: words gone", not g.bar and g.words == "")
    g.key(SEND)
    check(f"cancel {where}: nothing gets sent", g.sent == [], g.sent)
    g.key(START, CANCEL, START)
    check(f"cancel {where}: start over keeps listening", g.bar and g.ns.Voice.state == "listening")

def on(g):
    kind, target = g.ns.Dial.Target(g.ns.Dial)
    return f"{kind} {target}" if target else kind


g = Game()
g.key(START)
check("dial: team when in a team", on(g) == "PARTY", on(g))
g.g.fire("CHAT_MSG_WHISPER", "hi", "Thrall")
check("dial: a whisper while it listens rolls it to the reply", on(g) == "WHISPER Thrall", on(g))
g.key(CANCEL, START)
check("dial: and it's the default after that", on(g) == "WHISPER Thrall", on(g))
g.key(CANCEL)
g.say("on my way")
check("dial: it names them", on(g) == "WHISPER Thrall" and "Send" in g.prompts, g.prompts)
g.key(SEND)
check("dial: reply goes to them", g.sent == ["secure /w Thrall on my way "], g.sent)
g.g.fire("CHAT_MSG_WHISPER_INFORM", "on my way", "Thrall")
g.key(START)
check("dial: answered, so back to the team", on(g) == "PARTY", on(g))
g.key(CANCEL)
check("dial: D-pad is the game's again", not g.g.pad("PADDDOWN"))
g.say("pull")
g.g.fire("CHAT_MSG_WHISPER", "?", "Jaina")
check("dial: a whisper can't take words already on the bar", on(g) == "PARTY", on(g))
g.key(CANCEL)
g.combat(True)
g.key(START)
check("dial: in a fight, a whisper from just now is a reply", on(g) == "WHISPER Jaina", on(g))
g.key(CANCEL)
g.step(61)
g.key(START)
check("dial: in a fight, after a minute, the team", on(g) == "PARTY", on(g))
check("dial: in a fight, D-pad stays with the game", not g.g.pad("PADDDOWN"))
g.key(CANCEL)
g.combat(False)

g = Game()
g.say("lf tank")
buzz = g.g.buzz
check("dial: D-pad turns it", g.g.pad("PADDDOWN") and on(g) == "GUILD", on(g))
check("dial: vibrates", g.g.buzz > buzz)
g.step(1)
check("dial: rolls into place", g.ns.Dial.at == g.ns.Dial.turned)
g.key(SEND)
check("dial: turned after talking, sent there once", g.sent == ["secure /g lf tank "], g.sent)
g.key(START)
check("dial: your own pick sticks", on(g) == "GUILD", on(g))
g.key(CANCEL)
g.step(125)
g.key(START)
check("dial: ...for a while", on(g) == "PARTY", on(g))
seen = {on(g)}
for _ in range(7):
    g.g.pad("PADDUP")
    seen.add(on(g))
check("dial: goes round and round", seen == {"REPLY", "PARTY", "GUILD", "SAY", "YELL", "CHANNEL 1"}, seen)
g.key(CANCEL)

g = Game()
g.say("/g hello all")
check("dial: 'say in guild chat' rolls it", on(g) == "GUILD" and g.words == "hello all ", (on(g), g.words))
g.g.pad("PADDUP")
g.key(SEND)
check("dial: and you can still turn it", g.sent == ["secure /p hello all "], g.sent)
g.say("/e waves")
g.key(SEND)
check("dial: one that isn't on it", g.sent[-1] == "secure /e waves ", g.sent)
g.key(START)
g.key(CANCEL)

g = Game()
g.say("to the guild")
g.g.pad("PADDDOWN")
g.combat(True)
g.key(SEND)
check("dial: turned, then a fight starts", g.sent == ["api GUILD to the guild "], g.sent)

g = Game()
g.g.fire("CHAT_MSG_WHISPER", "hi", "Thrall")
g.say("secret")
g.ns.Keyboard.Show(g.ns.Keyboard)
check("dial: the keyboard keeps the target", g.ns.Keyboard.input.text == "/w Thrall secret ", g.ns.Keyboard.input.text)

g = Game()
g.g.grouped = False
g.g.fire("GROUP_ROSTER_UPDATE")
g.key(START)
check("dial: alone, Say", on(g) == "SAY", on(g))
g.key(CANCEL)
g.g.fire("CHAT_MSG_WHISPER_INFORM", "yo", "Jaina")
g.key(START)
check("dial: alone in a conversation, not out loud", on(g) == "WHISPER Jaina", on(g))
g.key(CANCEL)
g.g.grouped = True
g.g.fire("GROUP_ROSTER_UPDATE")
g.key(START)
g.g.grouped = False
g.g.fire("GROUP_ROSTER_UPDATE")
check("dial: group gone while talking, picks again", on(g) != "PARTY", on(g))
g = Game(dialPad=False, dialTap=False)
g.key(START)
check("dial: D-pad can be left alone", not g.g.pad("PADDDOWN"))

MOONWELL = """
function GetChannelList() return 1, "General - Elwynn Forest", false, 2, "Trade - City", true, 4, "LookingForGroup", false,
	6, "Community:123456789:1", false, 7, "ZugClub", false, 8, "AddonData", false end
function GetChatWindowChannels(i) if i == 1 then return "General", 1, "Community:123456789:1", 0, "zugclub", 0 end end
function EnumerateServerChannels() return "General", "Trade", "LookingForGroup" end
C_Club = { GetClubInfo = function(id) assert(id == "123456789") return { name = "Moonwell" } end,
	GetStreamInfo = function() return { name = "General", streamType = 0 } end }
ChatTypeInfo = { CHANNEL6 = { r = 130 / 255, g = 197 / 255, b = 1 } }
"""


def moonwell(**db):
    g = Game(**db)
    g.lua.execute(MOONWELL)
    return g


g = moonwell()
g.key(START)
seen = {on(g)}
for _ in range(9):
    g.g.pad("PADDUP")
    seen.add(on(g))
check("channels: yours are on the dial, an add-on's hidden one isn't",
      seen == {"REPLY", "PARTY", "GUILD", "SAY", "YELL", "CHANNEL 1", "CHANNEL 6", "CHANNEL 7"}, seen)
face = tuple(g.ns.Chat.FaceName(g.ns.Chat, "CHANNEL", 6))
check("channels: a community shows its name, in its color", face == ("Moonwell", "82c5ff", "/6"), face)
g.key(CANCEL)
for said, target, words in (
        ("Say in Moonwell, anyone on?", "CHANNEL 6", "Anyone on?"),
        ("In moon well chat, hello", "CHANNEL 6", "Hello"),
        ("Moonwell, who's up for Scholo", "CHANNEL 6", "Who's up for Scholo"),
        ("/w Moonwell I'm here", "CHANNEL 6", "I'm here"),
        ("Send to the zug club: hey", "CHANNEL 7", "Hey"),
        ("In channel six, hey", "CHANNEL 6", "Hey"),
        ("In channel 4, hey", "CHANNEL 4", "Hey"),
        ("Moonwell is a good book", "PARTY", "Moonwell is a good book"),
        ("In Moonwellia we fight", "PARTY", "In Moonwellia we fight"),
        ("In channel 9, hey", "PARTY", "In channel 9, hey"),
        ("Say hi to Moonwell", "PARTY", "Say hi to Moonwell")):
    g = moonwell()
    g.say(said)
    check(f"channels: {said!r}", on(g) == target and (g.words or "").strip() == words, (on(g), g.words))
g = moonwell()
g.say("Say in Moonwell, anyone on?")
g.key(SEND)
check("channels: sent there", g.sent == ["secure /6 Anyone on? "], g.sent)
g = moonwell()
g.say("In Moonwell.")
check("channels: only the name turns the dial and says nothing", on(g) == "CHANNEL 6" and not (g.words or "").strip(), (on(g), g.words))
g.say("hello")
g.key(SEND)
check("channels: then your words go there", g.sent == ["secure /6 hello "], g.sent)
g = moonwell()
g.g.fire("CHAT_MSG_WHISPER", "hi", "Moonwell")
g.say("/w Moonwell hello")
check("channels: a player with that name still gets whispers", on(g) == "WHISPER Moonwell", on(g))
g = moonwell()
C = g.ns.Chat
seen, now_ = [], 1
for _ in range(12):
    now_ = C.NextChannel(C, now_)
    seen.append(now_)
check("channels: the keyboard's list has them", seen[-3:] == ["Community:123456789:1", "ZugClub", 1], seen)
check("channels: the keyboard sends there", tuple(C.ChannelAt(C, "Community:123456789:1")) == ("CHANNEL", 6))
check("channels: on a character without it, Auto", C.ChannelAt(C, "Community:1:1") is None and "Auto" in C.ChannelLabel(C, "Community:1:1"))
check("channels: typing /moonwell works", tuple(C.Parse(C, "/moonwell hi")) == ("hi", "CHANNEL", 6))
g.ns.Keyboard.Show(g.ns.Keyboard)
g.say("Say in Moonwell, hi all")
check("channels: said into the keyboard", g.ns.Keyboard.input.text.strip() == "/6 Hi all", g.ns.Keyboard.input.text)
g = moonwell()
g.lua.execute("C_Club = nil")
check("channels: name not known yet", g.ns.Chat.FaceName(g.ns.Chat, "CHANNEL", 6)[0] == "Channel 6")

g = Game()
friend = ("CHAT_MSG_BN_WHISPER", "hey", "|Kq1|k", "", "", "", "", 0, 0, "", 0, 5, None, 77)
g.g.fire(*friend)
g.say("hey you")
check("dial: a Battle.net friend is a reply too", on(g) == "BN_WHISPER 77" and g.ns.Chat.FaceName(g.ns.Chat, "BN_WHISPER", 77)[0] == "Buddy", on(g))
g.key(SEND)
check("dial: and they get it", g.sent == ["bnet 77 hey you "], g.sent)
g.key(START)
check("dial: answered friend, back to the team", on(g) == "PARTY", on(g))

g = Game()
g.lua.execute("issecretvalue = function(v) return v == 'SECRET' end")
g.g.fire("CHAT_MSG_WHISPER", "hi", "SECRET")
g.say("who is this")
g.key(SEND)
check("dial: WoW hides the name: its own /r", g.sent == ["secure /r who is this "], g.sent)

g = Game()
g.g.fire("CHAT_MSG_WHISPER", "hi", "Thrall")
g.g.fire("PLAYER_LOGOUT")
tells = g.lua.eval("function(t) local o = {} for i, x in ipairs(t) do o[i] = x.kind .. ' ' .. x.target .. ' ' .. tostring(x.incoming) end return table.concat(o, ',') end")(g.g.ComunimateDB.tells)
check("dial: whispers are kept for /reload", tells == "WHISPER Thrall true", tells)
g.ns.Chat.tells, g.ns.Chat.lastTell = g.lua.table(), None
g.g.fire("PLAYER_ENTERING_WORLD", False, True)
g.key(START)
check("dial: still on the reply after /reload", on(g) == "WHISPER Thrall", on(g))
g.key(CANCEL)
g.say("/r coming")
check("dial: saying 'reply' too", on(g) == "WHISPER Thrall" and g.words == "coming ", (on(g), g.words))

g = Game()
g.lua.execute("ChatEdit_GetLastTellTarget = function() return 'Vol', 'WHISPER' end")
g.key(START)
check("dial: a whisper only WoW noticed", on(g) == "WHISPER Vol", on(g))

g = Game()
g.g.fire("CHAT_MSG_WHISPER", "test", "Me")
g.g.fire("CHAT_MSG_WHISPER_INFORM", "test", "Me")
g.key(START)
check("dial: whispering yourself to try it", on(g) == "WHISPER Me", on(g))

g = Game()
g.g.fire("CHAT_MSG_WHISPER", "spam", "Goldseller")
g.key(START)
g.g.pad("PADDDOWN")
g.key(STOP, TEXT)
g.g.typed("pulling ")
g.key(DONE, SEND)
g.step(125)
g.key(START)
check("dial: a whisper you turned away from stays away", on(g) == "PARTY" and "/p " in g.sent[0], (on(g), g.sent))

FRIENDS = """
bn = {
	{ 11, "Zed#1", true, "WoW", "Zedlock" },
	{ 12, "Amy#2", true, "Pro" },
	{ 13, "Gone#3", false },
	{ 14, "Bob#4", true, "WoW", "Bobmage" },
	{ 15, "Phone#5", true, "BSAp" },
}
function BNGetNumFriends() return #bn, 4 end
C_BattleNet.GetFriendAccountInfo = function(i)
	local f = bn[i]
	return { bnetAccountID = f[1], battleTag = f[2], accountName = "?", gameAccountInfo = { isOnline = f[3], clientProgram = f[4], characterName = f[5] } }
end
C_BattleNet.GetAccountInfoByID = function(id) for i, f in ipairs(bn) do if f[1] == id then return { battleTag = f[2] } end end end
chars = { { name = "Carl", connected = true }, { name = "Bobmage", connected = true }, { name = "Dora", connected = false } }
C_FriendList = { ShowFriends = function() end, GetNumFriends = function() return #chars end, GetFriendInfoByIndex = function(i) return chars[i] end }
"""


def friends(**db):
    g = Game(**db)
    g.lua.execute(FRIENDS)
    return g


g = friends()
g.key(START)
check("friends: prompt says where they are", "Friends" in g.prompts and "Pick" not in g.prompts, g.prompts)
check("friends: D-pad right slides them out", g.g.pad("PADDRIGHT") and g.ns.Dial.mode == "out")
g.step(1)
check("friends: ...all the way", g.ns.Dial.side.x == 92 and g.ns.Dial.side.frame.shown, g.ns.Dial.side.x)
order = [f"{f.name}/{f.above}" for f in g.ns.Dial.side.faces.values()]
check("friends: only those online, WoW first, nobody twice",
      order == ["Bob/Bobmage", "Carl/Friend", "Zed/Zedlock", "Amy/Overwatch", "Phone/Mobile"], order)
check("friends: prompts to pick or go back", all(w in g.prompts for w in ("Pick", "Channels")), g.prompts)
check("friends: up and down turn them", g.g.pad("PADDDOWN") and on(g) == "WHISPER Carl", on(g))
check("friends: cross picks one", g.g.pad("PAD1") and g.ns.Dial.mode == "over")
g.step(1)
check("friends: he covers the channel", g.ns.Dial.side.x == 0 and g.ns.Dial.side.frame.shown and on(g) == "WHISPER Carl", on(g))
check("friends: cross jumps again after that", not g.g.pad("PAD1") and "Pick" not in g.prompts)
g.key(STOP, TEXT)
g.g.typed("hey, what's up? ")
g.key(DONE, SEND)
check("friends: your words go to him, once", g.sent == ["secure /w Carl hey, what's up? "], g.sent)
g.key(START)
check("friends: he stays in front for a while", on(g) == "WHISPER Carl" and g.ns.Dial.mode is None and not g.ns.Dial.side.frame.shown, on(g))
g.key(CANCEL)
g.step(125)
g.key(START)
check("friends: then your team again", on(g) == "PARTY", on(g))

g = friends()
g.say("hey bob")
g.g.pad("PADDRIGHT")
g.step(15)
g.g.pad("PAD1")
g.step(15)
check("friends: your words wait while you look", g.words == "hey bob ", g.words)
g.key(SEND)
check("friends: picked after talking, a Battle.net friend", g.sent == ["bnet 14 hey bob "], g.sent)

g = friends()
g.say("oops")
g.g.pad("PADDRIGHT")
g.g.pad("PADDLEFT")
g.step(1)
check("friends: D-pad left puts them away", g.ns.Dial.mode is None and not g.ns.Dial.side.frame.shown and on(g) == "PARTY", on(g))
check("friends: and is the game's again", not g.g.pad("PADDLEFT"))
g.g.pad("PADDRIGHT")
g.g.pad("PAD1")
g.g.pad("PADDDOWN")
check("friends: turn on once he's picked", on(g) == "WHISPER Carl", on(g))
g.g.pad("PADDLEFT")
g.step(1)
check("friends: left from a picked one is the channel", on(g) == "PARTY" and not g.ns.Dial.side.frame.shown, on(g))
g.key(SEND)
check("friends: sent to the channel", g.sent == ["secure /p oops "], g.sent)

g = friends()
g.key(START)
g.g.pad("PADDRIGHT")
g.lua.execute("table.insert(bn, { 16, 'Al#6', true, 'WoW', 'Alwar' }); bn[4][3] = false; fire('BN_FRIEND_INFO_CHANGED')")
g.step(1.5)
faces = [f"{f.name}/{f.above}" for f in g.ns.Dial.side.faces.values()]
check("friends: someone comes on while you look, the one in front stays", on(g) == "BN_WHISPER 14" and "Al/Alwar" in faces and "Bob/Offline" in faces, (on(g), faces))
g.key(CANCEL)

g = friends()
g.g.fire("CHAT_MSG_WHISPER", "hi", "Thrall")
g.key(START)
g.g.pad("PADDRIGHT")
g.g.fire("CHAT_MSG_WHISPER", "hello?", "Jaina")
check("friends: a whisper doesn't take you off your friend", on(g) == "BN_WHISPER 14", on(g))
g.key(STOP, TEXT)
g.g.typed("/g hi guild ")
g.key(DONE)
check("friends: saying a channel goes there", on(g) == "GUILD" and g.ns.Dial.mode is None, on(g))

g = Game()
g.say("anyone")
g.g.pad("PADDRIGHT")
g.step(1)
check("friends: nobody online", g.ns.Dial.side.faces[1].above == "No friends" and on(g) == "PARTY", on(g))
g.g.pad("PAD1")
check("friends: cross just closes that", g.ns.Dial.mode is None)
g.key(SEND)
check("friends: and the channel gets it", g.sent == ["secure /p anyone "], g.sent)

g = friends(voiceSend="send")
g.key(START)
g.g.pad("PADDRIGHT")
g.key(STOP, TEXT)
g.g.typed("hey ")
g.key(DONE, SEND)
check("friends: 'send right away' waits for your pick", g.sent == [] and g.words == "hey ", g.sent)
g.g.pad("PADDDOWN")
g.g.pad("PAD1")
check("friends: then sends, once", g.sent == ["api WHISPER hey "] and not g.bar, g.sent)
g = friends(voiceSend="send")
g.say("quick")
g.key(SEND)
check("friends: 'send right away' as always otherwise", g.sent == ["secure /p quick "], g.sent)

g = friends()
g.say("secret")
g.g.pad("PADDRIGHT")
g.ns.Keyboard.Show(g.ns.Keyboard)
text = g.ns.Keyboard.input.text
check("friends: the keyboard keeps him too", text == "/w Bob#4 secret ", text)
g.ns.Keyboard.SendMessage(g.ns.Keyboard)
check("friends: and sends to him", g.sent == ["bnet 14 secret "], g.sent)

g = friends()
g.combat(True)
g.key(START)
check("friends: in a fight the D-pad and cross are the game's", not any(g.g.pad(b) for b in ("PADDRIGHT", "PADDLEFT", "PAD1")))
g.ns.Dial.tab.scripts.OnClick()
g.step(0.5)
g.ns.Dial.side.frame.scripts.OnMouseUp(None, "LeftButton")
check("friends: the mouse still works there", g.ns.Dial.mode == "over" and on(g) == "BN_WHISPER 14", on(g))
g.key(STOP, TEXT)
g.g.typed("busy ")
g.key(DONE, SEND)
check("friends: and it's sent", g.sent == ["bnet 14 busy "], g.sent)

g = friends()
g.lua.execute("down = true; IsKeyDown = function() return down end")
g.key(START)
g.g.pad("PADDRIGHT")
g.g.pad("PADDDOWN")
g.step(0.65)
held = g.ns.Dial.side.turned
g.g.down = False
g.step(0.5)
check("friends: hold the D-pad to run through them", held >= 3 and g.ns.Dial.side.turned - held <= 1, (held, g.ns.Dial.side.turned))
g.key(CANCEL)

g = friends()
g.lua.execute("issecretvalue = function(v) return v == 'Zed#1' or v == 'Carl' end")
g.key(START)
g.g.pad("PADDRIGHT")
check("friends: names WoW hides don't break it", len(g.ns.Dial.side.faces) == 4 and on(g).startswith("BN_WHISPER"), on(g))
g.key(CANCEL)
g.g.fire("CHAT_MSG_WHISPER", "hi", "Two Words")
g.say("hello")
g.key(SEND)
check("dial: a name of two words", g.sent == ["api WHISPER hello "], g.sent)

g = Game()
check("focus: nothing listens to the controller when the bar is away", not g.g.ComunimateVoicePad.pad)
g.key(START)
check("focus: prompts while it listens", all(w in g.prompts for w in ("Turn", "Done", "Cancel", "Back to game")) and not g.badge, g.prompts)
for b in ("PAD1", "PADLTRIGGER", "PADDLEFT", "PADFORWARD"):
    check(f"focus: {b} goes on to the game", not g.g.pad(b))
g.g.pad("PADBACK")
g.step(0.1)
check("focus: touch pad lets go, and shows itself", g.prompts == "" and g.badge)
check("focus: then the D-pad is the game's", not g.g.pad("PADDDOWN") and on(g) == "PARTY", on(g))
g.g.pad("PADBACK")
g.step(0.1)
check("focus: touch pad again takes it back", "Turn" in g.prompts and not g.badge)
was = on(g)
g.g.pad("PADDDOWN")
check("focus: D-pad turns it, one notch", was == "PARTY" and on(g) == "GUILD", on(g))
g.step(0.1)
g.key(CANCEL)
check("focus: bar gone, controller all the game's", not g.g.ComunimateVoicePad.pad and not g.g.pad("PADBACK"))

g = Game()
g.lua.execute("GamepadMode = { FrameControlsManager = { isUIFocused = false } }")
g.key(START)
g.lua.execute("GamepadMode.FrameControlsManager.isUIFocused = true")
g.step(0.1)
check("focus: a game window takes it: touch pad shows", g.prompts == "" and g.badge)
check("focus: D-pad works that window", not g.g.pad("PADDDOWN"))
g.lua.execute("GamepadMode.FrameControlsManager.isUIFocused = false")
g.step(0.1)
check("focus: window closed: it comes back", "Turn" in g.prompts and not g.badge)
g.key(CANCEL)
g.lua.execute("GamepadMode.FrameControlsManager.isUIFocused = true")
g.key(START)
check("focus: talking in the bank leaves the bank the controller", g.prompts == "" and g.badge)
g.g.pad("PADBACK")
g.step(0.1)
check("focus: until you jump", "Turn" in g.prompts)

g = Game()
g.say("help")
g.combat(True)
check("focus: a fight takes it all away", g.prompts == "" and not g.badge and not g.g.ComunimateVoicePad.pad and "Party" in g.hint, g.hint)
check("focus: every button is the game's in a fight", not any(g.g.pad(b) for b in ("PADDUP", "PADDDOWN", "PADBACK")))
g.combat(False)
check("focus: and after it, back", "Send" in g.prompts, g.prompts)
g = Game(cancelButton="PADBACK")
g.key(START)
check("focus: touch pad as cancel button: no jumping", "Back to game" not in g.prompts and "Turn" in g.prompts)

g = Game()
check("asks for /reload until the app knows where the bar is", any("/reload" in p for p in g.printed + (g.step(2) or g.printed)))
g.g.fire("PLAYER_LOGOUT")
at = g.g.ComunimateDB.voiceWaveAt
check("saves where the tube is", at == "0.31250 0.26667 0.18000 0.02889", at)
g = Game(voiceWaveAt=at)
g.step(2)
check("then stays quiet about it", not any("columns" in p for p in g.printed), g.printed)

g = Game()
badge, mic = g.ns.Badge.frame, g.ns.Voice.mic
check("mascot waits on screen", badge.shown)
g.key(START)
check("he jumps into the bulb and shouts", not badge.shown and mic.tex.endswith("_loud"), mic.tex)
g.key(STOP)
check("calm while writing", not badge.shown and mic.tex.endswith("_quiet"), mic.tex)
g.key(TEXT)
g.g.typed("Hi ")
g.key(DONE, SEND)
check("back on screen after sending", badge.shown and not g.bar)
g = Game(bulbPicture="mic")
g.key(START)
check("mic option: golden mic, mascot stays put", g.ns.Badge.frame.shown and g.ns.Voice.mic.tex.endswith("mic_gold"))

g = Game()
g.g.openReply()
g.ns.Voice.OnTalkButton(g.ns.Voice)
g.step(1.5)
check("reply open: no false 'app isn't running'", not g.bar, g.label)
g.say("on my way")
g.key(SEND)
check("reply open: the tap sends the reply, once", g.sent == ["chat box: on my way "], g.sent)
g.say("hello")
g.key(SEND)
check("after the reply, the voice bar works as usual", len(g.sent) == 2 and "hello" in g.sent[1], g.sent)
g.key(START)
g.g.openReply()
g.step(1)
g.key(STOP, TEXT)
g.g.typed("late reply ")
g.key(DONE, SEND)
g.step(0.2)
check("reply opened while talking: sent, bar not stuck", g.sent[-1] == "chat box: late reply " and not g.bar, (g.sent, g.bar))
g = Game(voiceSendKey="CTRL-SHIFT-F8")
check("old send key is moved over", g.g.binds[SEND] == "CLICK ComunimateVoiceSend")
g.ns.Keyboard.Show(g.ns.Keyboard)
g.say("typed on the keyboard")
g.key(SEND)
check("full keyboard open: sent once", len(g.sent) == 1, (g.sent, g.printed))

g = Game()
g.ns.Options.Show(g.ns.Options)
for i in range(1, len(g.ns.Options.pages) + 1):
    g.ns.Options.SelectPage(g.ns.Options, i)
check("settings window opens on every page", True)
sys.exit(1 if bad else 0)
