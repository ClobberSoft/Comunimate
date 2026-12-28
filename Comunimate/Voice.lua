-- Voice: what happens in game while you talk.
--
-- The Comunimate app listens to the mic and tells us what's going on with key
-- combos (temporary bindings, never saved):
--   start / stop   you started / finished talking
--   text ... done  your words are typed in between
--   send           you tapped to send (or chose "send right away")
--
-- The bar is a picture of a mic and a text box. It never listens to the
-- controller, so you can run, fight and use menus the whole time. Its text box
-- only has the keyboard for the split second in which the app types.

local _, ns = ...
local V = {}
ns.Voice = V

local BAR_W, BAR_H, MIC = 320, 34, 52
local THINKING_TIMEOUT = 12
local NOAPP_TIMEOUT = 6
local APP_WAIT = 0.75        -- how long to wait for the app after the talk button is pressed
local RECEIVE_TIMEOUT = 1.5  -- never hold on to the keyboard longer than this
local PENDING_TIME = 20      -- how long a message waits for your tap (the app uses the same)
local FAILED_TIME = 90       -- a message that couldn't go out stays longer
local TAP_TIME = 0.35
local BACKDROP = {
	bgFile = "Interface\\Buttons\\WHITE8X8",
	edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
	edgeSize = 12,
	insets = { left = 3, right = 3, top = 3, bottom = 3 },
}

-- V.state: nil | "listening" | "thinking" | "noapp"
-- V.failed: why the message on the bar couldn't be sent

----------------------------------------------------------------------
-- The bar
----------------------------------------------------------------------

function V:Build()
	if self.bar then return end
	local bar = CreateFrame("Frame", "ComunimateVoiceBar", UIParent)
	self.bar = bar
	bar:SetSize(MIC + 4 + BAR_W, MIC)
	bar:SetFrameStrata("HIGH")
	bar:SetClampedToScreen(true)
	bar:SetMovable(true)
	bar:EnableMouse(true)
	bar:RegisterForDrag("LeftButton")
	bar:SetScript("OnDragStart", bar.StartMoving)
	bar:SetScript("OnDragStop", function(f)
		f:StopMovingOrSizing()
		local point, _, relPoint, x, y = f:GetPoint()
		ns.db.voiceBarPosition = { point, relPoint, x, y }
	end)
	bar:SetScript("OnMouseUp", function(_, mouse)
		if mouse == "RightButton" then V:Clear() end
	end)
	bar:Hide()

	local mic = bar:CreateTexture(nil, "ARTWORK")
	mic:SetSize(MIC, MIC)
	mic:SetPoint("LEFT")
	mic:SetTexture("Interface\\AddOns\\Comunimate\\Media\\mic_gold")
	self.mic = mic
	-- Quick shrink and grow while listening.
	local pulse = mic:CreateAnimationGroup()
	pulse:SetLooping("BOUNCE")
	local grow = pulse:CreateAnimation("Scale")
	grow:SetScaleFrom(0.86, 0.86)
	grow:SetScaleTo(1.14, 1.14)
	grow:SetDuration(0.16)
	grow:SetOrigin("CENTER", 0, 0)
	self.pulse = pulse

	local box = CreateFrame("Frame", nil, bar, "BackdropTemplate")
	box:SetPoint("LEFT", mic, "RIGHT", 4, 0)
	box:SetSize(BAR_W, BAR_H)
	box:SetBackdrop(BACKDROP)
	box:SetBackdropColor(0.03, 0.025, 0.02, 0.85)
	box:SetBackdropBorderColor(0.55, 0.45, 0.25, 1)
	self.box = box
	-- What you see (wraps, so you can read a long message)...
	local label = box:CreateFontString(nil, "OVERLAY", "ChatFontNormal")
	label:SetPoint("LEFT", 10, 0)
	label:SetWidth(BAR_W - 20)
	label:SetJustifyH("LEFT")
	label:SetWordWrap(true)
	self.label = label
	-- ...and the invisible text box the app types into.
	local input = CreateFrame("EditBox", nil, box)
	input:SetAllPoints()
	input:SetAlpha(0)
	input:SetAutoFocus(false)
	input:SetMaxLetters(255)
	input:SetFontObject(ChatFontNormal)
	input:EnableMouse(false)
	input:SetScript("OnTextChanged", function() V:Refresh() end)
	input:SetScript("OnEnterPressed", function(eb) eb:ClearFocus() end)
	input:SetScript("OnEscapePressed", function(eb) eb:ClearFocus() end)
	input:SetScript("OnKeyDown", function(_, key) V:OnInputKey(key) end)
	self.input = input

	local hint = bar:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
	hint:SetPoint("TOPLEFT", box, "BOTTOMLEFT", 6, -3)
	hint:SetWidth(BAR_W - 12)
	hint:SetJustifyH("LEFT")
	self.hint = hint

	-- The send key "clicks" this, so WoW runs "/p message" as if you typed it.
	-- That's the only way an add-on may use Say outdoors. It's loaded with the
	-- message out of combat; in combat (WoW locks it) the chat API is used.
	local send = CreateFrame("Button", "ComunimateVoiceSend", UIParent, "SecureActionButtonTemplate")
	send:SetAttribute("type", "macro")
	send:SetAttribute("useOnKeyDown", true)
	send:RegisterForClicks("AnyDown")
	send:SetScript("PostClick", function() V:OnSendClicked() end)
	self.sendButton = send

	-- Timers run on their own frame, because the bar is often hidden.
	local driver = CreateFrame("Frame")
	driver:SetScript("OnUpdate", function(_, elapsed) V:OnUpdate(elapsed) end)
	driver:SetScript("OnEvent", function(_, event)
		if event == "PLAYER_REGEN_DISABLED" then
			V:Disarm()  -- last chance before combat locks the button
		else
			V:Arm()
		end
	end)
	driver:RegisterEvent("PLAYER_REGEN_DISABLED")
	driver:RegisterEvent("PLAYER_REGEN_ENABLED")

	self:ApplyLayout()
end

function V:ApplyLayout()
	local bar = self.bar
	if not bar then return end
	bar:SetScale(ns.db.voiceBarScale or 1)
	bar:ClearAllPoints()
	local p = ns.db.voiceBarPosition
	if p then
		bar:SetPoint(p[1], UIParent, p[2], p[3], p[4])
	else
		bar:SetPoint("BOTTOM", UIParent, "BOTTOM", 0, 230)
	end
	self:Refresh()
end

local function escape(s) return (s:gsub("|", "||")) end

function V:Text()
	local t = self.input and self.input:GetText() or ""
	return t:find("%S") and t or nil
end

function V:Refresh()
	if not self.bar then return end
	local state, words = self.state, self:Text()
	local shown = (state or words or self.receiving or self.preview) and not ns.Keyboard:IsShown()
	self.bar:SetShown(shown and true or false)

	local listening = state == "listening" or (self.preview and not state)
	if listening and shown then
		if not self.pulse:IsPlaying() then self.pulse:Play() end
	else
		self.pulse:Stop()
	end
	self.mic:SetDesaturated(state == "noapp")
	self.mic:SetAlpha((listening or words) and 1 or 0.7)

	if words then
		self.label:SetText(escape(words))
	elseif listening then
		self.label:SetText("|cffff6050Listening...|r")
	elseif state == "thinking" then
		self.label:SetText("|cffaaaaaaWriting...|r")
	elseif state == "noapp" then
		self.label:SetText("|cffff9900The Comunimate app isn't running, or is still starting.|r")
	else
		self.label:SetText("")
	end
	self.box:SetHeight(math.max(BAR_H, (self.label:GetStringHeight() or 0) + 16))

	if self.failed then
		self.hint:SetText("|cffff7f40" .. self.failed .. "|r")
	elseif words and not state and not self.receiving and ns.db.voiceSend ~= "send" then
		self.hint:SetText(self:TalkLabel() .. " Tap: send to " .. ns.Chat:Destination(words, ns.db.channel))
	else
		self.hint:SetText("")
	end
end

-- The talk button's icon, or the talk key's name if there's no controller.
function V:TalkLabel()
	if ns.db.talkKey and not ns.IsGamePadActive() then
		return "|cffffd100" .. (GetBindingText and GetBindingText(ns.db.talkKey) or ns.db.talkKey) .. "|r"
	end
	return ns.ButtonIcon(ns.db.talkButton, 14)
end

-- Show the bar for a few seconds (settings window), to size and place it.
function V:ShowPreview()
	self.preview = 10
	self:Refresh()
end

----------------------------------------------------------------------
-- State
----------------------------------------------------------------------

function V:SetState(state)
	self.state = state
	self.timer = (state == "thinking" and THINKING_TIMEOUT) or (state == "noapp" and NOAPP_TIMEOUT) or nil
	self:Refresh()
	ns.Keyboard:RefreshStatus()
	ns.Badge:SetState(state)
end

function V:OnUpdate(elapsed)
	if self.timer then
		self.timer = self.timer - elapsed
		if self.timer <= 0 then self:SetState(nil) end
	end
	if self.awaitApp then
		self.awaitApp = self.awaitApp - elapsed
		if self.awaitApp <= 0 then
			self.awaitApp = nil
			self:SetState("noapp")
		end
	end
	if self.receiving then
		self.receiving = self.receiving - elapsed
		if self.receiving <= 0 then self:OnDone() end
	end
	if self.preview then
		self.preview = self.preview - elapsed
		if self.preview <= 0 then
			self.preview = nil
			self:Refresh()
		end
	end
	-- A message nobody sends goes away by itself.
	if self.pending and not self.state and not self.receiving then
		self.pending = self.pending - elapsed
		if self.pending <= 0 then self:Clear() end
	end
end

-- Throw away the message on the bar.
function V:Clear()
	self.pending, self.failed = nil, nil
	self:Disarm()
	if self.input then
		self.input:ClearFocus()
		self.input:SetText("")
	end
	self:Refresh()
end

-- The full keyboard is opening: hand over the message so you can edit it.
function V:TakeText()
	local words = self:Text()
	if words then self:Clear() end
	return words
end

----------------------------------------------------------------------
-- Signals from the app
----------------------------------------------------------------------

function V:Signal(what)
	if ns.db.debug then ns:Print("voice: " .. what) end
	self.awaitApp = nil
	self.lastSignal = GetTime()
	self["On" .. what:sub(1, 1):upper() .. what:sub(2)](self)
end

function V:OnStart()
	if self.failed then self:Clear() end  -- start over after a message that couldn't go out
	self.startedAt = GetTime()
	-- "Show the keyboard when I talk". Never in combat: it takes over the controller.
	if ns.db.voiceShowsKeyboard and not ns.Keyboard:IsShown() and not InCombatLockdown() then ns.Keyboard:Show() end
	self:SetState("listening")
end

function V:OnStop()
	if self.state ~= "listening" then return end
	-- "Hold only": a tap isn't talking, so it opens and closes the keyboard.
	if ns.db.talkMode == "hold" and GetTime() - (self.startedAt or 0) < TAP_TIME then
		self:SetState(nil)
		if not InCombatLockdown() then ns.Keyboard:Toggle() end
		return
	end
	self:SetState("thinking")
end

function V:OnText()
	if ns.Keyboard:IsShown() then
		ns.Keyboard.input:SetFocus()
		return
	end
	self.receiving = RECEIVE_TIMEOUT
	self:Refresh()  -- a hidden text box can't be typed into
	self.input:SetFocus()
	self.input:SetCursorPosition(#(self.input:GetText() or ""))
end

function V:OnDone()
	self.receiving = nil
	self.input:ClearFocus()
	-- (You may already be talking again.)
	if self.state == "thinking" then self:SetState(nil) end
	if self:Text() then
		self.pending = PENDING_TIME
		self:Arm()
	end
	self:Refresh()
end

function V:OnSend()
	if ns.Keyboard:IsShown() then
		self:SetState(nil)
		ns.Keyboard:SendMessage()
	end
end

----------------------------------------------------------------------
-- Sending
----------------------------------------------------------------------

-- Load the secure button with the message (only possible out of combat).
function V:Arm()
	local words = self:Text()
	if InCombatLockdown() or not words or ns.Keyboard:IsShown() then return end
	local macro = ns.Chat:MacroFor(words, ns.Chat:ChannelAt(ns.db.channel))
	self.sendButton:SetAttribute("macrotext", macro)
	self.armed = macro ~= nil
end

function V:Disarm()
	if self.sendButton and not InCombatLockdown() then self.sendButton:SetAttribute("macrotext", nil) end
	self.armed = false
end

-- Runs right after the secure button did its part (or nothing, if not loaded).
function V:OnSendClicked()
	self:Signal("send")
	if ns.Keyboard:IsShown() then return end
	if self.state == "listening" then self:SetState(nil) end  -- the tap that sends also began listening
	local words = self:Text()
	if not words then return end
	local ok, err = true, nil
	if not self.armed then ok, err = ns.Chat:Send(words, ns.Chat:ChannelAt(ns.db.channel)) end
	if ok then
		ns.Suggest:Learn(words)
		self:Clear()
	else
		self.failed = tostring(err) .. " (Open the keyboard to edit or send it.)"
		self.pending = FAILED_TIME
		self:Refresh()
	end
end

----------------------------------------------------------------------
-- Keys
----------------------------------------------------------------------

local KEYS = {
	{ "voiceStartKey", "start", "COMUNIMATE_VOICE_START" },
	{ "voiceStopKey", "stop", "COMUNIMATE_VOICE_STOP" },
	{ "voiceTextKey", "text", "COMUNIMATE_VOICE_TEXT" },
	{ "voiceDoneKey", "done", "COMUNIMATE_VOICE_DONE" },
	{ "voiceSendKey", "send" },
}

-- Out of combat only (Keyboard:SetupVoiceKeys takes care of that).
function V:BindKeys(owner)
	for _, k in ipairs(KEYS) do
		if k[3] then
			SetOverrideBinding(owner, true, ns.db[k[1]], k[3])
		else
			SetOverrideBindingClick(owner, true, ns.db[k[1]], "ComunimateVoiceSend")
		end
	end
end

local function isDown(fn) return fn() and true or false end
local function matchesKey(spec, key)
	local mods, k = (spec or ""):match("^(.-)%-?([^%-]+)$")
	if not k or k ~= key then return false end
	return (mods:find("CTRL") ~= nil) == isDown(IsControlKeyDown)
		and (mods:find("SHIFT") ~= nil) == isDown(IsShiftKeyDown)
		and (mods:find("ALT") ~= nil) == isDown(IsAltKeyDown)
end

-- While one of our text boxes has the keyboard, bindings don't run: it hears
-- the app's keys itself.
function V:OnInputKey(key)
	if not ns.db.voiceOpensKeyboard then return end
	for _, k in ipairs(KEYS) do
		if matchesKey(ns.db[k[1]], key) then
			self:Signal(k[2])
			return
		end
	end
end

-- The game saw the talk button go down. The app does the listening; all we do
-- is notice if it doesn't answer.
function V:OnTalkButton()
	if self.state == "listening" or GetTime() - (self.lastSignal or 0) < 0.5 then return end
	self.awaitApp = APP_WAIT
end
