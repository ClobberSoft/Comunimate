-- Voice: what happens in game while you talk.
--
-- The Comunimate app listens to the mic and tells us what's going on with key
-- combos (temporary bindings, never saved):
--   start / stop   you started / finished talking
--   text ... done  your words are typed in between
--   send           you tapped to send (or chose "send right away")
--   cancel         throw it away
--
-- The bar is a thermometer: a red bulb with your mascot (or a mic) in it, and a tube for your
-- words. While you talk, the app draws live voice columns over the tube's line
-- (add-ons can't hear the mic); we save where the tube is for it. The bar never listens to the
-- controller, so you can run, fight and use menus the whole time. Its text box
-- only has the keyboard for the split second in which the app types.

local _, ns = ...
local V = {}
ns.Voice = V

local MEDIA = "Interface\\AddOns\\Comunimate\\Media\\"
local BULB, MIC, FACE = 72, 56, 50  -- the face leaves a ring of red around it
local TUBE_X, TUBE_W, TUBE_H = 34, 356, 38  -- the tube starts behind the bulb...
local DIAL_IN = 18                          -- ...and ends inside the chat dial
local TEXT_X, TEXT_W = 82, 272              -- inside the tube, right of the bulb
local WAVE_W, WAVE_H = 288, 26
local TUBE_EDGE, TUBE_CORNER = 60 / 128, 18 -- see tools/thermo_art.py
local THINKING_TIMEOUT = 12
local NOAPP_TIMEOUT = 6
local APP_WAIT = 0.75        -- how long to wait for the app after the talk button is pressed
local RECEIVE_TIMEOUT = 1.5  -- never hold on to the keyboard longer than this
local PENDING_TIME = 20      -- how long a message waits for your tap (the app uses the same)
local FAILED_TIME = 90       -- a message that couldn't go out stays longer
local TAP_TIME = 0.35

-- Nine pieces of one picture: the round ends keep their shape at any size.
local function makeTube(frame)
	local e, c = TUBE_EDGE, TUBE_CORNER
	local cuts = { { 0, e }, { e, 1 - e }, { 1 - e, 1 } }
	for col = 1, 3 do
		for row = 1, 3 do
			local t = frame:CreateTexture(nil, "BACKGROUND")
			t:SetTexture(MEDIA .. "tube")
			t:SetTexCoord(cuts[col][1], cuts[col][2], cuts[row][1], cuts[row][2])
			t:SetPoint("LEFT", frame, col == 3 and "RIGHT" or "LEFT", ({ 0, c, -c })[col], 0)
			t:SetPoint("RIGHT", frame, col == 1 and "LEFT" or "RIGHT", ({ c, -c, 0 })[col], 0)
			t:SetPoint("TOP", frame, row == 3 and "BOTTOM" or "TOP", 0, ({ 0, -c, c })[row])
			t:SetPoint("BOTTOM", frame, row == 1 and "TOP" or "BOTTOM", 0, ({ -c, c, 0 })[row])
		end
	end
end

-- V.state: nil | "listening" | "thinking" | "noapp"
-- V.failed: why the message on the bar couldn't be sent
-- V.held: "send right away", but you're still choosing a friend

----------------------------------------------------------------------
-- The bar
----------------------------------------------------------------------

function V:Build()
	if self.bar then return end
	local bar = CreateFrame("Frame", "ComunimateVoiceBar", UIParent)
	self.bar = bar
	bar:SetSize(TUBE_X + TUBE_W - DIAL_IN + ns.Dial.WIDTH, BULB)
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
		V:CheckWavePlace()
	end)
	bar:SetScript("OnMouseUp", function(_, mouse)
		if mouse == "RightButton" then V:Clear() end
	end)
	bar:Hide()

	local box = CreateFrame("Frame", nil, bar)
	box:SetPoint("LEFT", TUBE_X, 0)
	box:SetSize(TUBE_W, TUBE_H)
	makeTube(box)
	self.box = box

	ns.Dial:Build(bar)
	ns.Focus:Build(bar)

	-- The bulb sits on top of the tube's end.
	local front = CreateFrame("Frame", nil, bar)
	front:SetSize(BULB, BULB)
	front:SetPoint("LEFT")
	front:SetFrameLevel(box:GetFrameLevel() + 5)
	local glow = front:CreateTexture(nil, "BACKGROUND")
	glow:SetTexture(MEDIA .. "bulb_glow")
	glow:SetBlendMode("ADD")
	glow:SetSize(BULB * 1.45, BULB * 1.45)
	glow:SetPoint("CENTER")
	self.glow = glow
	local bulb = front:CreateTexture(nil, "BORDER")
	bulb:SetTexture(MEDIA .. "bulb")
	bulb:SetAllPoints()
	self.bulb = bulb
	local mic = front:CreateTexture(nil, "ARTWORK")
	mic:SetPoint("CENTER")
	self.mic = mic
	-- Quick shrink and grow while listening.
	local pulse = mic:CreateAnimationGroup()
	pulse:SetLooping("BOUNCE")
	local grow = pulse:CreateAnimation("Scale")
	grow:SetScaleFrom(0.88, 0.88)
	grow:SetScaleTo(1.08, 1.08)
	grow:SetDuration(0.16)
	grow:SetOrigin("CENTER", 0, 0)
	self.pulse = pulse

	-- The straight line your voice makes columns on.
	local wave = CreateFrame("Frame", nil, bar)
	wave:SetPoint("LEFT", TEXT_X, 0)
	wave:SetSize(WAVE_W, WAVE_H)
	local line = wave:CreateTexture(nil, "ARTWORK")
	line:SetColorTexture(0.88, 0.2, 0.14, 0.6)
	line:SetHeight(1)
	line:SetPoint("LEFT")
	line:SetPoint("RIGHT")
	self.wave = wave

	-- What you see (wraps, so you can read a long message)...
	local label = box:CreateFontString(nil, "OVERLAY", "ChatFontNormal")
	label:SetPoint("LEFT", bar, "LEFT", TEXT_X, 0)
	label:SetWidth(TEXT_W)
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
	hint:SetPoint("TOPLEFT", box, "BOTTOMLEFT", TEXT_X - TUBE_X, -3)
	hint:SetWidth(WAVE_W)
	hint:SetJustifyH("LEFT")
	self.hint = hint

	-- Cancel with the mouse: throws away the words on the bar.
	local x = CreateFrame("Button", nil, box)
	x:SetSize(24, 24)
	x:SetPoint("RIGHT", box, "RIGHT", -DIAL_IN - 4, 0)
	x.label = x:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
	x.label:SetPoint("CENTER", 0, 1)
	x.label:SetText("x")
	x:SetScript("OnEnter", function(b) b.label:SetTextColor(1, 0.35, 0.25) end)
	x:SetScript("OnLeave", function(b) b.label:SetTextColor(1, 0.82, 0) end)
	x:SetScript("OnClick", function() V:Clear() end)
	self.cancelX = x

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
			V:ClaimCancel(false)
			ns.Focus:Fight(true)
		else
			V:Arm()
			ns.Focus:Fight(false)
		end
	end)
	driver:RegisterEvent("PLAYER_REGEN_DISABLED")
	driver:RegisterEvent("PLAYER_REGEN_ENABLED")

	self.cancelOwner = CreateFrame("Frame")
	self.waveAt = ns.db.voiceWaveAt  -- what the app knows
	self:ApplyLayout()
	C_Timer.After(2, function() V:CheckWavePlace() end)
end

----------------------------------------------------------------------
-- Telling the app where the tube is
----------------------------------------------------------------------

-- "left bottom width height" of the line, as fractions of the screen.
function V:WavePlace()
	local w = self.wave
	local left, bottom = w:GetLeft(), w:GetBottom()
	if not left or not bottom then return nil end
	local s = w:GetEffectiveScale()
	local sw, sh = UIParent:GetWidth() * UIParent:GetEffectiveScale(), UIParent:GetHeight() * UIParent:GetEffectiveScale()
	return ("%.5f %.5f %.5f %.5f"):format(left * s / sw, bottom * s / sh, w:GetWidth() * s / sw, w:GetHeight() * s / sh)
end

function V:SaveWavePlace()
	if self.wave then ns.db.voiceWaveAt = self:WavePlace() or ns.db.voiceWaveAt end
end

-- WoW only hands our settings to the app on /reload, so say when it's needed.
function V:CheckWavePlace()
	if not ns.db.voiceWaves or not ns.db.voiceOpensKeyboard then return end
	local now, known = self:WavePlace(), self.waveAt
	if not now or now == self.toldAbout then return end
	local a, b = { strsplit(" ", now) }, { strsplit(" ", known or "") }
	for i = 1, 4 do
		if math.abs(tonumber(a[i]) - (tonumber(b[i]) or -1)) > 0.002 then
			self.toldAbout = now
			ns:Print("type /reload once so the live voice columns line up with the voice bar.")
			return
		end
	end
end

----------------------------------------------------------------------
-- Drawing
----------------------------------------------------------------------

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
	-- With the full keyboard open the words go there, but still show that we're listening.
	local shown = state == "listening" or ((state or words or self.receiving or self.preview) and not ns.Keyboard:IsShown())
	self.bar:SetShown(shown and true or false)
	local up = shown and (state or words) and state ~= "noapp" and true or false
	ns.Focus:Refresh(up)
	self:ClaimCancel(up)

	local listening = state == "listening" or (self.preview and not state)
	if listening and shown then
		if not self.pulse:IsPlaying() then self.pulse:Play() end
	else
		self.pulse:Stop()
	end
	-- The mascot shouts while you talk and calms down after; the mic just sits there.
	local face = ns.db.bulbPicture ~= "mic"
	self.mic:SetTexture(face and ns.Mascot:Path(listening) or (MEDIA .. "mic_gold"))
	self.mic:SetSize(face and FACE or MIC, face and FACE or MIC)
	ns.Badge:UpdateShown()
	self.mic:SetDesaturated(state == "noapp")
	self.bulb:SetDesaturated(state == "noapp")
	self.bulb:SetVertexColor(listening and 1 or 0.75, listening and 1 or 0.75, listening and 1 or 0.75)
	self.glow:SetShown(listening)
	self.wave:SetShown(listening)
	self.cancelX:SetShown(words and not listening)

	if listening then
		self.label:SetText("")
	elseif words then
		self.label:SetText(escape(words))
	elseif state == "thinking" then
		self.label:SetText("|cffaaaaaaWriting...|r")
	elseif state == "noapp" then
		self.label:SetText("|cffff9900The Comunimate app isn't running, or is still starting.|r")
	else
		self.label:SetText("")
	end
	self.box:SetHeight(math.max(TUBE_H, (self.label:GetStringHeight() or 0) + 20))

	if self.failed then
		self.hint:SetText("|cffff7f40" .. self.failed .. "|r")
	elseif listening and words then
		self.hint:SetText("|cffaaaaaaAdding to:|r " .. escape(words))
	elseif ns.Focus.on then
		self.hint:SetText("")  -- the prompts say it
	elseif self.held then
		self.hint:SetText("|cffffd100Click the friend who gets it.|r     " .. self:CancelLabel())
	elseif words and not state and not self.receiving and ns.db.voiceSend ~= "send" then
		self.hint:SetText(self:TalkLabel() .. " Send to " .. ns.Chat:Destination(words, ns.Dial:Target()) .. "     " .. self:CancelLabel())
	elseif listening and state then
		self.hint:SetText(self:CancelLabel())
	else
		self.hint:SetText("")
	end
	ns.Focus:Draw(self:Prompts())
end

-- Is the mascot in the bulb right now? (Then the one on screen steps aside.)
function V:HasMascot()
	return self.bar and self.bar:IsShown() and ns.db.bulbPicture ~= "mic" or false
end

-- The talk button's icon, or the talk key's name if there's no controller.
function V:TalkLabel()
	if ns.db.talkKey and not ns.IsGamePadActive() then
		return "|cffffd100" .. (GetBindingText and GetBindingText(ns.db.talkKey) or ns.db.talkKey) .. "|r"
	end
	return ns.ButtonIcon(ns.db.talkButton, 14)
end

-- What the buttons do now -> { icons, what it does, ... }
function V:Prompts()
	local actions = { ns.ButtonIcon("DPAD_VERTICAL", 21), "Turn" }
	local function add(icon, does) actions[#actions + 1] = icon; actions[#actions + 1] = does end
	local mode = ns.Dial.mode
	if ns.Dial:Does("PAD1") then add(ns.ButtonIcon("PAD1", 21), self.held and "Send" or "Pick") end
	if ns.Dial:Does("PADDLEFT") then add(ns.ButtonIcon("PADDLEFT", 21), "Channels") end
	if not mode and ns.Dial:Does("PADDRIGHT") then add(ns.ButtonIcon("PADDRIGHT", 21), "Friends") end
	local talk = ns.ButtonIcon(ns.db.talkButton, 21)
	if self.state == "listening" then
		if ns.db.talkMode ~= "hold" then add(talk, "Done") end
	elseif not self.state and self:Text() and ns.db.voiceSend ~= "send" then
		add(talk, "Send")
	end
	add(ns.db.cancelButton and ns.ButtonIcon(ns.db.cancelButton, 21) or talk .. talk, "Cancel")
	return actions
end

function V:CancelLabel()
	if ns.db.cancelButton then return ns.ButtonIcon(ns.db.cancelButton, 14) .. " Cancel" end
	return self:TalkLabel() .. self:TalkLabel() .. " Cancel"
end

-- While the bar is up, the cancel button is ours, so the game doesn't also do
-- its own thing with it. With the controller on the bar, D-pad up and down turn
-- the dial. WoW doesn't allow
-- that in combat: there the game hears cancel too, and keeps the D-pad.
function V:ClaimCancel(on)
	if InCombatLockdown() or not self.cancelOwner then return end
	if ns.Focus.fight then on = false end  -- about to be locked
	local cancel = on and ns.db.cancelButton or nil
	local dial = on and ns.Focus.on or false
	local turns, want = {}, tostring(cancel) .. tostring(dial)
	for _, button in ipairs(dial and ns.Dial.BUTTONS or {}) do
		turns[button] = ns.Dial:Does(button)
		want = want .. tostring(turns[button])
	end
	if want == (self.claimed or "nilfalse") then return end
	self.claimed = want
	ClearOverrideBindings(self.cancelOwner)
	for button, turn in pairs(turns) do
		SetOverrideBinding(self.cancelOwner, true, button, "COMUNIMATE_DIAL_" .. (turn == -1 and "UP" or turn == 1 and "DOWN" or turn:upper()))
	end
	if cancel then SetOverrideBinding(self.cancelOwner, true, cancel, "COMUNIMATE_VOICE_NOTHING") end
end

-- Show the bar for a few seconds (settings window), to size and place it.
function V:ShowPreview()
	self.preview = 10
	if not self.bar:IsShown() then ns.Dial:Open() end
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
	-- If you open a chat box while talking we miss "stop", so don't stay on "listening".
	if self:ChatBoxOpen() then
		self.missed = self.missed or self.state == "listening"
	elseif self.missed then
		self.missed = nil
		if self.state == "listening" then self:SetState(nil) end
	end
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
	ns.Focus:Tick()
	-- A message nobody sends goes away by itself.
	if self.pending and not self.state and not self.receiving then
		self.pending = self.pending - elapsed
		if self.pending <= 0 then self:Clear() end
	end
end

-- Throw away the message on the bar.
function V:Clear()
	self.pending, self.failed, self.held = nil, nil, nil
	ns.Dial:SetMode(nil)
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
	if not words then return nil end
	-- The keyboard has its own channel: say so if the dial was on another one.
	local kind, target = ns.Dial:Target()
	if words:sub(1, 1) ~= "/" and ns.Chat:Destination(words, kind, target) ~= ns.Chat:Destination(words, ns.Chat:ChannelAt(ns.db.channel)) then
		if kind == "WHISPER" or kind == "BN_WHISPER" then
			words = ns.Chat:WhisperTo(kind, target) .. words
		else
			words = ns.Chat:MacroFor(words, kind, target) or words
		end
	end
	self:Clear()
	return words
end

----------------------------------------------------------------------
-- Signals from the app
----------------------------------------------------------------------

function V:Signal(what)
	if ns.db.debug then ns:Print("voice: " .. what) end
	self.awaitApp = nil
	self.lastSignal = GetTime()
	ns.News:HeardApp()
	self["On" .. what:sub(1, 1):upper() .. what:sub(2)](self)
end

function V:OnStart()
	self.missed = nil
	if self.failed then self:Clear() end  -- start over after a message that couldn't go out
	if not self:Text() then ns.Dial:Open() end  -- (adding to a message: it stays where it is)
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
		self.toKeyboard = (ns.Keyboard.input:GetText() or "") == ""
		ns.Keyboard.input:SetFocus()
		return
	end
	self.receiving = RECEIVE_TIMEOUT
	self.had = self.input:GetText() or ""
	self:Refresh()  -- a hidden text box can't be typed into
	self.input:SetFocus()
	self.input:SetCursorPosition(#(self.input:GetText() or ""))
end

function V:OnDone()
	self.receiving = nil
	self.input:ClearFocus()
	self:FollowSlash()
	if self.toKeyboard then  -- "Say in Moonwell, ..." into the keyboard
		self.toKeyboard = nil
		local slash = ns.Chat:Spoken(ns.Keyboard.input:GetText() or "")
		if slash then ns.Keyboard.input:SetText(slash) end
	end
	-- (You may already be talking again.)
	if self.state == "thinking" then self:SetState(nil) end
	if self:Text() then
		self.pending = PENDING_TIME
		self:Arm()
	end
	self:Refresh()
end

-- "Say in party chat, ..." arrives as "/p ...": roll the dial there instead.
function V:FollowSlash()
	local text, had = self.input:GetText() or "", self.had or ""
	self.had = nil
	local spoken = text:sub(1, #had) == had and ns.Chat:Spoken(text:sub(#had + 1))
	if spoken then text = had .. spoken end
	if text:sub(1, 1) == "/" then
		had = ""
	elseif text:sub(1, #had) ~= had or text:sub(#had + 1, #had + 1) ~= "/" then
		return
	end
	local msg, kind, target = ns.Chat:Parse(text:sub(#had + 1), nil)
	if not msg then return end
	ns.Dial:Go(kind, target)
	if spoken or msg:find("%S") then self.input:SetText(had .. msg) end
end

-- The dial is on somebody else now.
function V:OnTarget()
	self.failed = nil
	if self.armed then self:Disarm() end
	if self.pending then
		if ns.Dial.mode then self.pending = math.max(self.pending, PENDING_TIME) end  -- don't lose it while you look
		self:Arm()
	end
	self:Refresh()
end

-- You're still going through your friends, so "send right away" has to wait.
local function choosing() return ns.db.voiceSend == "send" and ns.Dial:Choosing() end

function V:OnCancel()
	self.receiving = nil
	self.state, self.timer = nil, nil
	self:Clear()
	self:SetState(nil)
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
	if choosing() or self.held then return end
	local macro = ns.Chat:MacroFor(words, ns.Dial:Target())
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
	if choosing() and not self.armed then
		self.held, self.pending = true, FAILED_TIME
		return self:Refresh()
	end
	self:Send(words, self.armed)
end

-- You picked a friend, with a message waiting for one.
function V:SendHeld()
	local words = self:Text()
	if self.held and words then self:Send(words) end
end

-- sent: the secure button did it already
function V:Send(words, sent)
	local ok, err = true, nil
	if not sent then ok, err = ns.Chat:Send(words, ns.Dial:Target()) end
	if ok then
		local kind, target = ns.Dial:Target()
		ns.Chat:Answered(kind, target, ns.Dial.byHand and ns.Dial.pick and ns.Dial.pick.at)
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
	{ "voiceCancelKey", "cancel", "COMUNIMATE_VOICE_CANCEL" },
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
			if k[2] == "send" and key == "ENTER" then
				-- The text box hears this as Enter too, and that already sends.
				self.awaitApp, self.lastSignal = nil, GetTime()
				self:SetState(nil)
			else
				self:Signal(k[2])
			end
			return
		end
	end
end

-- Is a text box that isn't ours (WoW's chat box, say) taking all the keys? The
-- app's words go straight into it, and its send key works there as Enter.
function V:ChatBoxOpen()
	local focus = GetCurrentKeyBoardFocus and GetCurrentKeyBoardFocus()
	return focus and focus ~= self.input and focus ~= ns.Keyboard.input or false
end

-- The game saw the talk button go down. The app does the listening; all we do
-- is notice if it doesn't answer.
function V:OnTalkButton()
	if self:ChatBoxOpen() then return end  -- we can't hear the app then
	if self.state == "listening" or GetTime() - (self.lastSignal or 0) < 0.5 then return end
	self.awaitApp = APP_WAIT
end
