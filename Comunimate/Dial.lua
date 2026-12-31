-- The dial on the end of the voice bar: who your words go to.
--
-- It picks for you when you start talking (see D:Default). A whisper arriving
-- while it listens rolls it to the reply, but once your words are on the bar it
-- stays put, so they can't go to somebody else. D-pad up and down turn it while the bar has the controller
-- (Focus.lua); so do the mouse wheel, a click, and saying "Reply" or "Say in party".
--
-- D-pad right slides out a second dial: your friends who are online. While it's
-- out, your words go to the friend in front. Pick one and it slides back, over
-- the channels. D-pad left returns to them.

local _, ns = ...
local D = {}
ns.Dial = D

local MEDIA = "Interface\\AddOns\\Comunimate\\Media\\"
local WIDTH, HEIGHT = 92, 68
D.WIDTH = WIDTH
local FACE, ROUND = WIDTH, HEIGHT / 2  -- the wheel: how wide, and how far its face is from its middle
local TEXT = FACE - 14
local NAMES = ROUND * 0.85         -- names stay a little inside its edge
local STRIPS, SLOTS = 12, 5       -- pieces of leather, and names, on the half you can see
local STEP = math.pi / 3          -- from one name to the next
local PULL, DRAG = 420, 26        -- the spring that rolls it into place
local PICK_TIME = 120             -- your own choice lasts this long
local WAITING_TIME = 900          -- an unanswered whisper is worth a reply this long...
local WAITING_IN_FIGHT = 60       -- ...but in a fight your team soon comes first
local ON_DIAL = 3                 -- how many people you whispered with fit on it
local OUT = WIDTH                 -- how far the friends slide out
local SLIDE = 14                  -- how quickly
local HOLD, REPEAT = 0.4, 0.1     -- hold the D-pad to run through a long list
local LOOK_AGAIN = 1              -- at most this often, when friends come and go

local TEAMS = { PARTY = true, RAID = true, INSTANCE_CHAT = true }

-- Two wheels: this one, and your friends.
D.faces, D.at, D.turned, D.speed = {}, 0, 0, 0
local side = { faces = {}, at = 0, turned = 0, speed = 0, x = 0 }
D.side = side
-- D.mode: nil (just the channels) | "out" (choosing a friend) | "over" (one picked)

local NOBODY = { name = "online", above = "No friends", color = "999999", nobody = true }

local function same(a, b) return a and b and a.kind == b.kind and a.target == b.target end

----------------------------------------------------------------------
-- What's on it
----------------------------------------------------------------------

local function find(faces, face)
	for i, f in ipairs(faces) do
		if same(f, face) then return i end
	end
end

-- Only what you can use right now.
function D:List()
	local faces = {}
	local function add(kind, target)
		local face = { kind = kind, target = target }
		if not find(faces, face) then faces[#faces + 1] = face end
	end
	for i, tell in ipairs(ns.Chat.tells) do
		if i <= ON_DIAL then add(tell.kind, tell.target) end
	end
	if #faces == 0 then add("REPLY") end  -- always there; WoW may know more than we do
	if IsInGroup(LE_PARTY_CATEGORY_INSTANCE or 2) then add("INSTANCE_CHAT") end
	if IsInRaid(LE_PARTY_CATEGORY_HOME or 1) then add("RAID") end
	if IsInGroup(LE_PARTY_CATEGORY_HOME or 1) then add("PARTY") end
	if IsInGuild and IsInGuild() then add("GUILD") end
	for _, ch in ipairs(ns.Chat:OwnChannels()) do add("CHANNEL", ch.number) end
	add("SAY")
	add("YELL")
	for _, name in ipairs({ "General", "Trade" }) do
		local number = ns.Chat:ChannelNumber(name)
		if number then add("CHANNEL", number) end
	end
	if self.extra then add(self.extra.kind, self.extra.target) end  -- "/e waves", say
	local pick = self.pick  -- a friend you just wrote to
	if pick and pick.friend and GetTime() - pick.at < PICK_TIME then add(pick.kind, pick.target) end
	return faces
end

-- Who you most likely want to talk to.
function D:Default(faces)
	local now, tell = GetTime(), ns.Chat.tells[1]
	local waiting = ns.Chat:Waiting()
	local team = ns.Chat:AutoType()
	team = TEAMS[team] and { kind = team } or nil
	if waiting and now - waiting.at > (team and InCombatLockdown() and WAITING_IN_FIGHT or WAITING_TIME) then waiting = nil end

	-- 1. What you chose yourself a moment ago, unless someone whispered since.
	local pick = self.pick
	if pick and now - pick.at < PICK_TIME and find(faces, pick) and not (waiting and waiting.at > pick.at) then return pick end
	-- 2. Someone is waiting for an answer.
	if waiting then return waiting end
	-- 3. Your team.
	if team then return team end
	-- 4. Alone: still in a conversation? Then don't say it out loud.
	if tell and now - tell.at < PICK_TIME then return tell end
	return { kind = "SAY" }
end

local function front(wheel) return wheel.faces[wheel.turned % math.max(1, #wheel.faces) + 1] end

function D:Current() return front(self) end

-- The friend your words go to, if any.
function D:Friend()
	local face = self.mode and front(side)
	return face and not face.nobody and face or nil
end

-- Friends are out, and none is picked yet.
function D:Choosing() return self.mode == "out" and self:Friend() ~= nil end

-- -> chatType, target
function D:Target()
	local face = self:Friend() or self:Current()
	if not face then
		self:Open()
		face = self:Current()
	end
	return face.kind, face.target
end

-- Swap the faces, with this one in front.
local function setFaces(wheel, faces, face)
	local i = (find(faces, face) or 1) - 1
	wheel.faces, wheel.at, wheel.turned = faces, i + wheel.at - wheel.turned, i
	wheel.drawn = nil
end

function D:SetFaces(faces, face) setFaces(self, faces, face) end

-- You start talking: go to the likely one.
function D:Open()
	self.extra, self.byHand = nil, nil
	self:SetMode(nil)
	side.x = 0
	if side.frame then side.frame:Hide() end
	ns.Chat:CheckLastTell()
	local faces = self:List()
	self.at, self.speed = self.turned, 0
	self:SetFaces(faces, self:Default(faces))
end

-- Someone whispered, or your group changed: other faces, same one in front.
-- tell: who whispered you just now.
function D:Update(tell)
	local face = self:Current()
	if not face or not ns.Voice.bar or not ns.Voice.bar:IsShown() then return end
	local faces = self:List()
	self:SetFaces(faces, find(faces, face) and face or self:Default(faces))
	-- Nothing said yet, not turned by you, and you'll see it before it's sent: go to the reply.
	if tell and ns.Voice.state == "listening" and ns.db.voiceSend ~= "send" and not self.byHand and not ns.Voice:Text() then
		self:RollTo(tell)
		self:Tap(0.5)
	end
	ns.Voice:OnTarget()
end

----------------------------------------------------------------------
-- Turning
----------------------------------------------------------------------

local function safely(fn, ...) if type(fn) == "function" then pcall(fn, ...) end end

-- A light tap in your hands. The game would go on for about a second, so it's
-- stopped at once (by the last one, if you turn quickly).
local taps = 0
function D:Tap(strength)
	if not ns.db.dialTap or not C_GamePad then return end
	taps = taps + 1
	local this = taps
	safely(C_GamePad.SetVibration, "Low", strength)
	safely(C_GamePad.SetVibration, "High", strength * 0.6)
	C_Timer.After(0.05, function() if taps == this then safely(C_GamePad.StopVibration) end end)
end

local function chosen(self)
	local friend = self:Friend()
	local face = friend or self:Current()
	self.byHand = true
	self.pick = { kind = face.kind, target = face.target, at = GetTime(), friend = friend ~= nil }
	safely(PlaySound, SOUNDKIT and SOUNDKIT.IG_MAINMENU_OPTION_CHECKBOX_ON)
	self:Tap(0.5)
	ns.Voice:OnTarget()
end

function D:Turn(by)
	local wheel = self.mode and side or self
	if #wheel.faces < 2 or not ns.Voice.bar:IsShown() then return end
	wheel.turned = wheel.turned + by
	chosen(self)
end

-- The short way round.
function D:RollTo(face)
	local n = #self.faces
	local by = (find(self.faces, face) - 1 - self.turned) % n
	if by > n / 2 then by = by - n end
	self.turned = self.turned + by
end

-- You said "Reply" or "Say in party chat".
function D:Go(kind, target)
	local face = { kind = kind, target = target }
	if #self.faces == 0 then self:Open() end
	local friends = self.mode ~= nil
	if friends and same(face, self:Friend()) then return end
	if friends then self:SetMode(nil) end
	if same(face, self:Current()) then
		if friends then chosen(self) end
		return
	end
	if not find(self.faces, face) then
		self.extra = face
		self:SetFaces(self:List(), self:Current())
	end
	self:RollTo(face)
	chosen(self)
end

----------------------------------------------------------------------
-- Friends
----------------------------------------------------------------------

function D:SetMode(mode)
	local was = self.mode
	self.mode, self.holding = mode, nil
	self.drawn, side.drawn = nil, nil
	if side.frame and mode ~= was then
		if mode == "over" then side.top = true end      -- slides over the channels
		if was == "out" and not mode then side.top = false end  -- back in behind them
		self:Layer()
		if mode and not was then side.frame:Show() side.frame:SetAlpha(1) end
		if mode then self.news:Listen() else self.news:Stop() end
		self:DrawTab()
	end
end

-- Swap in who's online now. Whoever is in front stays there, even if they just
-- left: your words must never jump to somebody else.
function D:LoadFriends()
	local faces, face = ns.Chat:Friends(), front(side)
	if self.mode and face and not face.nobody and not find(faces, face) then
		face.above, face.color = "Offline", "808080"
		table.insert(faces, math.min(side.turned % #side.faces + 1, #faces + 1), face)
	end
	if #faces == 0 then faces[1] = NOBODY end
	setFaces(side, faces, face)
end

-- D-pad right.
function D:OpenFriends()
	if self.mode == "out" or not ns.Voice.bar:IsShown() then return end
	ns.Chat:AskFriends()
	if not self.mode then
		side.x, side.top = 0, false
		side.faces, side.at, side.turned, side.speed = {}, 0, 0, 0
	end
	self:LoadFriends()
	self:SetMode("out")
	chosen(self)
end

-- Cross: this one.
function D:Pick()
	if self.mode == "out" then
		if not self:Friend() then return self:Back() end
		self:SetMode("over")
		chosen(self)
	end
	ns.Voice:SendHeld()
end

-- D-pad left: never mind, a channel after all.
function D:Back()
	if not self.mode then return end
	self:SetMode(nil)
	chosen(self)
end

-- What a button does on the bar right now, or nil: then it's the game's.
D.BUTTONS = { "PADDUP", "PADDDOWN", "PADDLEFT", "PADDRIGHT", "PAD1" }
function D:Does(button)
	if button == ns.db.talkButton or button == ns.db.cancelButton then return nil end
	if button == "PADDUP" then return -1 end
	if button == "PADDDOWN" then return 1 end
	if button == "PADDRIGHT" then return "right" end
	if button == "PADDLEFT" then return self.mode and "left" or nil end
	if button == "PAD1" then return (self.mode == "out" or ns.Voice.held) and "pick" or nil end
end

-- The D-pad went down: keep turning through friends for as long as it is.
function D:Hold(button, by)
	self.holding = self.mode and type(by) == "number" and { button = button, by = by, at = GetTime() + HOLD } or nil
end

local function keepTurning(self)
	local h = self.holding
	if not h then return end
	if not ns.Focus.on or not ns.PadDown(h.button) then
		self.holding = nil
	elseif GetTime() >= h.at then
		h.at = GetTime() + REPEAT
		self:Turn(h.by)
	end
end

----------------------------------------------------------------------
-- Drawing
----------------------------------------------------------------------

-- The leather rolls by, with the names on it, over and over.
local function draw(wheel, dim)
	if wheel.drawn == wheel.at then return end
	wheel.drawn = wheel.at
	local strip = math.pi / STRIPS
	for i, s in ipairs(wheel.strips) do
		local v = ((i - 1) * strip + wheel.at * STEP) * ROUND / FACE
		v = v - math.floor(v)
		s:SetTexCoord(0, 1, v, v + strip * ROUND / FACE)
	end
	local middle = math.floor(wheel.at + 0.5)
	for i, s in ipairs(wheel.slots) do
		local n = middle + i - (SLOTS + 1) / 2
		local round = (n - wheel.at) * STEP
		local face = wheel.faces[n % math.max(1, #wheel.faces) + 1]
		if not face or math.abs(round) > 1.35 or (#wheel.faces == 1 and n ~= wheel.turned) then
			s:Hide()
		else
			local name, color, above = face.name, face.color, face.above
			if not name then name, color, above = ns.Chat:FaceName(face.kind, face.target) end
			local r, g, b = tonumber(color:sub(1, 2), 16) / 255, tonumber(color:sub(3, 4), 16) / 255, tonumber(color:sub(5, 6), 16) / 255
			s:SetPoint("CENTER", wheel.frame, "CENTER", 0, -NAMES * math.sin(round))
			s:SetAlpha(math.cos(round) ^ 2 * (dim and 0.35 or 1))
			s.name:SetText(name)
			s.name:SetTextColor(r, g, b)
			s.name:SetPoint("CENTER", 0, above and -6 or 0)
			s.above:SetText(above or "")
			s:Show()
		end
	end
end

local function spin(wheel, elapsed)
	if wheel.at == wheel.turned and wheel.speed == 0 then return end
	local left = math.min(elapsed, 0.1)
	while left > 0 do  -- small steps, or a slow frame throws it about
		local t = math.min(left, 0.01)
		wheel.speed = wheel.speed + ((wheel.turned - wheel.at) * PULL - wheel.speed * DRAG) * t
		wheel.at = wheel.at + wheel.speed * t
		left = left - t
	end
	if math.abs(wheel.turned - wheel.at) < 0.001 and math.abs(wheel.speed) < 0.01 then wheel.at, wheel.speed = wheel.turned, 0 end
end

-- Move the friends to where they belong, and put them away once they're there.
local function slide(self, elapsed)
	local f, goal = side.frame, self.mode == "out" and OUT or 0
	if side.x ~= goal then
		side.x = side.x + (goal - side.x) * math.min(1, elapsed * SLIDE)
		if math.abs(goal - side.x) < 0.5 then side.x = goal end
		f:SetPoint("RIGHT", f:GetParent(), "RIGHT", side.x, 0)
	end
	if self.mode then return end
	if side.top then  -- on top of the channels: fade away
		side.alpha = (side.alpha or 1) - elapsed * 6
		f:SetAlpha(math.max(0, side.alpha))
		if side.alpha > 0 then return end
	elseif side.x ~= 0 then
		return
	end
	f:Hide()
end

-- Behind the channels, or on top of them.
function D:Layer()
	side.alpha = 1
	local level = self.level + (side.top and 7 or -5)
	side.frame:SetFrameLevel(level)
	for _, s in ipairs(side.slots) do s:SetFrameLevel(level + 1) end
end

-- The little arrow for the mouse.
function D:DrawTab()
	self.tab:SetShown(self.mode ~= "out")
	self.tab.label:SetText(self.mode and "<" or ">")
end

-- Light falls on the middle of the wheel and fades where it curves away.
local function light(texture, above, below)
	local function shade(turn) return 0.08 + 0.92 * math.sin(turn) end
	local top, bottom = shade(above), shade(below)
	local ok = pcall(function()
		texture:SetGradient("VERTICAL", CreateColor(bottom, bottom, bottom, 1), CreateColor(top, top, top, 1))
	end)
	if not ok then
		local both = (top + bottom) / 2
		texture:SetVertexColor(both, both, both)
	end
end

local function buildWheel(wheel, f)
	wheel.frame = f
	f:SetSize(WIDTH, HEIGHT)
	f:SetClipsChildren(true)  -- names end where the wheel does
	f:EnableMouse(true)
	f:EnableMouseWheel(true)
	f:SetScript("OnMouseWheel", function(_, delta) D:Turn(delta > 0 and -1 or 1) end)
	wheel.strips = {}
	for i = 1, STRIPS do
		local s = f:CreateTexture(nil, "BACKGROUND")
		s:SetTexture(MEDIA .. "dial_wheel", "REPEAT", "REPEAT")
		local top, bottom = ROUND * math.cos((i - 1) * math.pi / STRIPS), ROUND * math.cos(i * math.pi / STRIPS)
		s:SetPoint("TOP", f, "CENTER", 0, top)
		s:SetSize(FACE, top - bottom)
		light(s, (i - 1) * math.pi / STRIPS, i * math.pi / STRIPS)
		wheel.strips[i] = s
	end
	wheel.slots = {}
	for i = 1, SLOTS do
		local s = CreateFrame("Frame", nil, f)
		s:SetSize(TEXT, 26)
		s.name = s:CreateFontString(nil, "ARTWORK", "GameFontNormal")
		s.name:SetWidth(TEXT)
		s.name:SetWordWrap(false)
		s.name:SetShadowOffset(1, -1)
		s.above = s:CreateFontString(nil, "ARTWORK", "GameFontHighlightSmall")
		s.above:SetPoint("CENTER", 0, 7)
		s.above:SetWidth(TEXT)
		s.above:SetWordWrap(false)
		wheel.slots[i] = s
	end
	-- A dark line down each side, so two wheels next to each other stay apart.
	for _, edge in ipairs({ "LEFT", "RIGHT" }) do
		local line = f:CreateTexture(nil, "BORDER")
		line:SetColorTexture(0.05, 0.01, 0.01, 1)
		line:SetSize(2, HEIGHT)
		line:SetPoint(edge)
	end
end

-- Friends coming and going, only heard while their dial is out.
local FRIEND_EVENTS = { "FRIENDLIST_UPDATE", "BN_FRIEND_INFO_CHANGED", "BN_FRIEND_ACCOUNT_ONLINE", "BN_FRIEND_ACCOUNT_OFFLINE" }
local function buildNews()
	local news = CreateFrame("Frame")
	function news:Listen() for _, e in ipairs(FRIEND_EVENTS) do pcall(self.RegisterEvent, self, e) end end
	function news:Stop() side.changed = nil for _, e in ipairs(FRIEND_EVENTS) do pcall(self.UnregisterEvent, self, e) end end
	news:SetScript("OnEvent", function() side.changed = side.changed or GetTime() end)
	return news
end

function D:Build(bar)
	local f = CreateFrame("Frame", nil, bar)
	f:SetPoint("RIGHT")
	self.level = bar:GetFrameLevel() + 6
	f:SetFrameLevel(self.level)
	buildWheel(self, f)
	f:SetScript("OnMouseUp", function(_, mouse)
		if mouse ~= "LeftButton" then return end
		if D.mode == "out" then D:Back() else D:Turn(1) end
	end)

	local g = CreateFrame("Frame", nil, bar)
	g:SetPoint("RIGHT")
	g:SetClampedToScreen(true)
	buildWheel(side, g)
	g:SetScript("OnMouseUp", function(_, mouse)
		if mouse ~= "LeftButton" then return end
		if D.mode == "out" then D:Pick() else D:Turn(1) end
	end)
	g:Hide()
	self.news = buildNews()

	local tab = CreateFrame("Button", nil, bar)
	tab:SetSize(20, 32)
	tab:SetPoint("LEFT", f, "RIGHT", 0, 0)
	tab.label = tab:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
	tab.label:SetPoint("CENTER")
	tab:SetScript("OnEnter", function(t) t.label:SetTextColor(1, 1, 1) end)
	tab:SetScript("OnLeave", function(t) t.label:SetTextColor(1, 0.82, 0) end)
	tab:SetScript("OnClick", function() if D.mode then D:Back() else D:OpenFriends() end end)
	self.tab = tab
	self:Layer()
	self:DrawTab()

	f:SetScript("OnUpdate", function(_, elapsed)
		spin(D, elapsed)
		draw(D, D.mode == "out" and D:Friend() ~= nil)
		if not g:IsShown() then return end
		keepTurning(D)
		if side.changed and GetTime() - side.changed >= LOOK_AGAIN then
			side.changed = nil
			local had = D:Friend()
			D:LoadFriends()
			if D:Friend() ~= nil and not had then chosen(D) end
			D.drawn = nil
		end
		spin(side, elapsed)
		draw(side)
		slide(D, elapsed)
	end)

	local events = CreateFrame("Frame")
	events:RegisterEvent("GROUP_ROSTER_UPDATE")
	events:RegisterEvent("PLAYER_GUILD_UPDATE")
	events:SetScript("OnEvent", function()
		local team = ns.Chat:AutoType()
		if team ~= D.team then D.team, D.pick = team, nil end  -- another group: choose afresh
		D:Update()
	end)
	self.team = ns.Chat:AutoType()
	self:Open()
end

-- The D-pad, while the voice bar has the controller (Focus.lua). The press comes
-- in there or, if something else kept it from us, through a key binding: once each.
function Comunimate_Dial(does)
	if not ns.Voice or not ns.Voice.bar or D.pressed == GetTime() then return end
	D.pressed = GetTime()
	if does == "right" then D:OpenFriends()
	elseif does == "left" then D:Back()
	elseif does == "pick" then D:Pick()
	else D:Turn(does) end
end
