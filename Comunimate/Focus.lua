-- Does the voice bar have the controller? The same way as in Profiteer:
--   it does     the bar of button prompts is under it, and the D-pad turns the dial
--   it doesn't  the game's little touch pad is on it: press that to jump to it
-- It has it when you start talking, unless you're in one of the game's windows.
-- Never in combat: WoW won't let us borrow buttons there, and you need them.
--
-- (Like Profiteer, this never hands our bar to the game's own window manager:
-- that taints it, and the game then blocks things. We only read from it.)

local _, ns = ...
local F = { on = false, can = false }
ns.Focus = F

local JUMP = "PADBACK"  -- the touch pad, as WoW reports it (View on an Xbox controller)

-- Does the game have the controller in a window of its own?
local function gameFocused()
	local ok, on = pcall(function() return rawget(GamepadMode.FrameControlsManager, "isUIFocused") end)
	return ok and on == true
end

local function jumps() return ns.db.talkButton ~= JUMP and ns.db.cancelButton ~= JUMP end

local function pass(yes)
	if F.pad and not InCombatLockdown() then
		F.pad:SetPropagateKeyboardInput(yes)
		F.passing = yes
	end
end

----------------------------------------------------------------------
-- Pictures
----------------------------------------------------------------------

-- The game's own "jump here" picture, made from its template (nil if this
-- version of the game doesn't have it).
local function nativeHint(parent)
	local ok, hint = pcall(CreateFrame, "Frame", nil, parent, "FrameFocusJumpHintTemplate")
	if ok and hint and hint.GetRegions and C_Texture then return hint end
end

local touchpad
local function touchpadIcon(size)
	if touchpad == nil then
		touchpad = false
		local probe = nativeHint(UIParent)
		if probe then
			probe:Hide()
			for _, region in ipairs({ probe:GetRegions() }) do
				local atlas = region.GetAtlas and region:GetAtlas()
				if atlas and atlas ~= "" then touchpad = "|A:" .. atlas .. ":%d:%d|a" break end
			end
		end
	end
	if touchpad then return touchpad:format(size, math.floor(size * 1.5)) end
	return ns.ButtonIcon("TOUCHPAD", size)
end

function F:Build(bar)
	local b = CreateFrame("Frame", nil, bar, "BackdropTemplate")
	b:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 12 })
	b:SetBackdropColor(0.13, 0.10, 0.12, 1)
	b:SetBackdropBorderColor(0.79, 0.65, 0.44, 1)
	b:SetHeight(36)
	b:SetClampedToScreen(true)
	b.label = b:CreateFontString(nil, "OVERLAY", "GameFontNormal")
	b.label:SetPoint("CENTER")
	b.label:SetWordWrap(false)
	b:Hide()
	self.prompts = b

	local badge = nativeHint(bar)
	if not badge then
		badge = CreateFrame("Frame", nil, bar)
		badge:SetSize(36, 24)
		badge.label = badge:CreateFontString(nil, "OVERLAY", "GameFontNormal")
		badge.label:SetPoint("CENTER")
		badge.label:SetText(ns.ButtonIcon("TOUCHPAD", 26))
	end
	badge:ClearAllPoints()
	badge:SetPoint("CENTER", bar, "BOTTOM", 0, -14)
	badge:SetFrameLevel(bar:GetFrameLevel() + 20)
	badge:Hide()
	self.badge = badge

	-- Hears the controller first, but only while the bar is up, and lets every
	-- press through except the ones that do something here.
	local pad = CreateFrame("Frame", "ComunimateVoicePad", UIParent)
	pad:SetSize(1, 1)
	pad:SetFrameStrata("TOOLTIP")
	pad:SetFrameLevel(9000)
	pad:SetScript("OnGamePadButtonDown", function(_, button) F:OnButton(button) end)
	self.pad = pad
	pass(true)
end

----------------------------------------------------------------------
-- Having it or not
----------------------------------------------------------------------

function F:OnButton(button)
	if not self.can or InCombatLockdown() then return end
	pass(true)
	if button == JUMP and jumps() then
		self.on, self.gave = not self.on, nil
		ns.Dial:Tap(0.25)
		ns.Voice:Refresh()
	elseif self.on and ns.Dial:Does(button) then
		local does = ns.Dial:Does(button)
		Comunimate_Dial(does)
		ns.Dial:Hold(button, does)
	else
		return
	end
	pass(false)  -- this press was for us
	C_Timer.After(0, function() pass(true) end)
end

-- up: the bar is up, with something to do on it.
function F:Refresh(up)
	local can = up and ns.db.dialPad and ns.IsGamePadActive() and not self.fight and not InCombatLockdown()
		and not ns.Keyboard:IsShown() and self.passing ~= nil or false
	if can and not self.can then
		self.game, self.gave = gameFocused(), nil
		self.on = not self.game
	elseif not can then
		self.on = false
	end
	if can ~= self.can then
		self.can = can
		self.pad:EnableGamePadButton(can)
	end
end

-- One of the game's windows takes the controller, or gives it back.
function F:Tick()
	if self.passing == nil then pass(true) end  -- we loaded in a fight
	if not self.can then return end
	local game = gameFocused()
	if game == self.game then return end
	self.game = game
	if game and self.on then
		self.on, self.gave = false, true
	elseif not game and self.gave then
		self.on, self.gave = true, nil
	else
		return
	end
	ns.Voice:Refresh()
end

-- A fight starts (last chance before WoW locks everything), or ends.
function F:Fight(on)
	self.fight = on
	pass(true)
	ns.Voice:Refresh()
end

-- actions: { icons, what it does, ... }
function F:Draw(actions)
	self.badge:SetShown(self.can and not self.on and jumps())
	local b = self.prompts
	b:SetShown(self.on)
	if not self.on then return end
	local parts = {}
	for i = 1, #actions, 2 do parts[#parts + 1] = actions[i] .. " " .. actions[i + 1] end
	if jumps() then parts[#parts + 1] = touchpadIcon(21) .. " Back to game" end
	b.says = table.concat(parts, "    ")
	b.label:SetText(b.says)
	local bar = ns.Voice.bar
	local width = (b.label:GetStringWidth() or 300) + 28
	b:SetWidth(width)
	b:SetScale(math.min(1, bar:GetWidth() / width))
	b:ClearAllPoints()
	-- Under the bar, and lower when a long message makes the tube taller.
	b:SetPoint("TOP", bar, "BOTTOM", 0, -4 - math.max(0, (ns.Voice.box:GetHeight() - 38) / 2))
end
