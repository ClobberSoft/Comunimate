-- Sending chat messages.
--
-- Uses the chat API directly from a button press. It deliberately never opens,
-- fills or "presses Enter" on Blizzard's own chat box: doing that from an add-on
-- taints the chat box and WoW then shows "has been blocked from an action only
-- available to the Blizzard UI".

local _, ns = ...
local Chat = {}
ns.Chat = Chat

-- Channel picker (D-pad down). "Auto" picks Instance / Raid / Party / Say.
local CHANNELS = {
	{ label = "Auto" },
	{ label = "Party",    chatType = "PARTY",         color = "aaaaff" },
	{ label = "Raid",     chatType = "RAID",          color = "ff7f00" },
	{ label = "Instance", chatType = "INSTANCE_CHAT", color = "ff7f00" },
	{ label = "Guild",    chatType = "GUILD",         color = "40ff40" },
	{ label = "Say",      chatType = "SAY",           color = "ffffff" },
	{ label = "Yell",     chatType = "YELL",          color = "ff4040" },
	{ label = "General",  chatType = "CHANNEL", channel = "General", default = 1, color = "ffc0c0" },
	{ label = "Trade",    chatType = "CHANNEL", channel = "Trade",   default = 2, color = "ffc0c0" },
	{ label = "Reply",    chatType = "WHISPER", reply = true,        color = "ff80ff" },
}

-- Who whispered you last (for Reply and /r), and who you've been whispering
-- with (for the voice bar's dial). Our own record. Kinds:
--   WHISPER     target: a character's name
--   BN_WHISPER  target: a Battle.net friend's number (name: what to show)
--   REPLY       WoW wouldn't tell us who. Its own /r still knows.
Chat.tells = {}  -- newest first: { kind, target, name, at, answered }

local function hidden(v) return issecretvalue and issecretvalue(v) or false end

function Chat:Record(kind, target, name, mine)
	local tell = { kind = kind, target = target, name = name, at = GetTime(), answered = mine or false }
	for i, old in ipairs(self.tells) do
		if old.kind == kind and old.target == target then table.remove(self.tells, i) break end
	end
	table.insert(self.tells, 1, tell)
	self.tells[9] = nil
	if not mine then self.lastTell = tell end
	ns.Dial:Update(not mine and tell or nil)
end

local function withoutRealm(who)
	local name = who
	pcall(function() name = who:gsub("%-" .. (GetNormalizedRealmName() or "") .. "$", "") end)
	return name
end

local readable
local whispers = CreateFrame("Frame")
whispers:RegisterEvent("CHAT_MSG_WHISPER")
whispers:RegisterEvent("CHAT_MSG_WHISPER_INFORM")  -- one you sent, from anywhere
whispers:RegisterEvent("CHAT_MSG_BN_WHISPER")
whispers:RegisterEvent("CHAT_MSG_BN_WHISPER_INFORM")
whispers:RegisterEvent("PLAYER_ENTERING_WORLD")
whispers:SetScript("OnEvent", function(_, event, a, who, ...)
	if event == "PLAYER_ENTERING_WORLD" then
		-- /reload shouldn't make us forget who's waiting for an answer.
		local saved = ns.db and ns.db.tells
		if ns.db then ns.db.tells = nil end
		if saved and who == true and #Chat.tells == 0 then  -- who: is this a /reload?
			Chat.tells = saved
			for i = #saved, 1, -1 do
				if saved[i].incoming then Chat.lastTell = saved[i] end
			end
		end
		return
	end
	local mine = event:find("INFORM") ~= nil
	if event:find("BN_") then
		local id = select(11, ...)
		if hidden(id) or type(id) ~= "number" then id = nil end
		local name
		pcall(function()
			local info = C_BattleNet.GetAccountInfoByID(id)
			name = info.battleTag and info.battleTag:match("^[^#]+") or info.accountName
		end)
		if hidden(name) then name = nil end
		if id then
			pcall(function() Chat.friendTags[id] = readable(C_BattleNet.GetAccountInfoByID(id).battleTag) end)
		end
		if id then return Chat:Record("BN_WHISPER", id, name or "Friend", mine) end
	elseif not hidden(who) and type(who) == "string" and who ~= "" then
		local name = withoutRealm(who)
		if mine and name == UnitName("player") then return end  -- whispering yourself isn't an answer
		return Chat:Record("WHISPER", name, name, mine)
	end
	if not mine then Chat:Record("REPLY", nil, nil, false) end
end)

function Chat:SaveTells()
	for _, tell in ipairs(self.tells) do tell.incoming = tell == self.lastTell end
	ns.db.tells = self.tells
end

----------------------------------------------------------------------
-- Friends who are online
----------------------------------------------------------------------

local GAMES = {
	App = "Battle.net", BSAp = "Mobile", Fen = "Diablo IV", D3 = "Diablo III", OSI = "Diablo II",
	Pro = "Overwatch", WTCG = "Hearthstone", S2 = "StarCraft II", S1 = "StarCraft",
}
Chat.friendNames, Chat.friendTags = {}, {}  -- Battle.net friend's number -> name, "Name#1234"

function readable(v) return not hidden(v) and type(v) == "string" and v ~= "" and v or nil end

-- WoW's own list of character friends may be old: ask for a new one.
function Chat:AskFriends()
	if C_FriendList and C_FriendList.ShowFriends then pcall(C_FriendList.ShowFriends) end
end

-- -> { { kind, target, name, color, above }, ... } Those playing WoW first, then by name.
function Chat:Friends()
	local list, playing = {}, {}
	local function add(face, group, favorite)
		face.color = self.TYPE_COLORS[face.kind]
		face.order = group .. (favorite and "0" or "1") .. face.name:lower()
		list[#list + 1] = face
	end
	local ok, count = pcall(BNGetNumFriends)
	for i = 1, ok and not hidden(count) and tonumber(count) or 0 do
		pcall(function()
			local info = C_BattleNet.GetFriendAccountInfo(i)
			local game, id = info.gameAccountInfo, info.bnetAccountID
			if hidden(id) or hidden(game.isOnline) or not game.isOnline then return end
			local tag = readable(info.battleTag)
			local name = tag and tag:match("^[^#]+") or readable(info.accountName) or "Friend"
			self.friendNames[id], self.friendTags[id] = name, tag
			local program = readable(game.clientProgram)
			local who = program == (BNET_CLIENT_WOW or "WoW") and readable(game.characterName)
			if who then playing[who] = true end
			local above = who or GAMES[program] or "In a game"
			if info.isDND == true or game.isGameBusy == true then above = "Busy"
			elseif info.isAFK == true or game.isGameAFK == true then above = "Away" end
			add({ kind = "BN_WHISPER", target = id, name = name, above = above },
				who and 1 or (program == "App" or program == "BSAp") and 3 or 2, info.isFavorite == true)
		end)
	end
	ok, count = pcall(function() return C_FriendList.GetNumFriends() end)
	for i = 1, ok and not hidden(count) and tonumber(count) or 0 do
		pcall(function()
			local info = C_FriendList.GetFriendInfoByIndex(i)
			local name = readable(info.name)
			if not name or hidden(info.connected) or not info.connected then return end
			name = withoutRealm(name)
			if playing[name] then return end  -- also a Battle.net friend: once is enough
			add({ kind = "WHISPER", target = name, name = name:match("^[^%-]+"),
				above = info.dnd == true and "Busy" or info.afk == true and "Away" or "Friend" }, 1)
		end)
	end
	table.sort(list, function(a, b) return a.order < b.order end)
	return list
end

-- What to type before a message to this person. Battle.net friends have no slash
-- command in WoW; ours is their full tag, so it can't be mistaken for a character.
function Chat:WhisperTo(kind, target)
	if kind == "BN_WHISPER" then return "/w " .. (self.friendTags[target] or "#" .. target) .. " " end
	return "/w " .. target .. " "
end

local function friendByTag(self, tag)
	for id, known in pairs(self.friendTags) do
		if known:lower() == tag:lower() then return id end
	end
	return tonumber(tag:match("^#(%d+)$"))
end

-- WoW's own idea of who whispered last, in case we missed it.
function Chat:CheckLastTell()
	local get = ChatEdit_GetLastTellTarget or (ChatFrameUtil and ChatFrameUtil.GetLastTellTarget)
	if not get then return end
	local ok, who, kind = pcall(get)
	if not ok or hidden(who) or hidden(kind) or type(who) ~= "string" or who == "" or kind == "BN_WHISPER" then return end
	local name = withoutRealm(who)
	if name == self.seenTell then return end
	self.seenTell = name
	for _, tell in ipairs(self.tells) do
		if tell.target == name then return end
	end
	self:Record("WHISPER", name, name, false)
end

-- The newest whisper you haven't answered, or nil.
function Chat:Waiting()
	for _, tell in ipairs(self.tells) do
		if not tell.answered then return tell end
	end
end

-- You sent something. before: whispers up to then were left for what they are.
function Chat:Answered(kind, target, before)
	for _, tell in ipairs(self.tells) do
		if (tell.kind == kind and tell.target == target) or (before and tell.at <= before) then tell.answered = true end
	end
end

-- Who "Reply" goes to -> kind, target
function Chat:ReplyTo()
	self:CheckLastTell()
	local tell = self.lastTell
	if tell then return tell.kind, tell.target end
	return "REPLY"
end

function Chat:ReplyName()
	local tell = self.lastTell
	return tell and tell.name
end

-- The number of a joined chat channel ("General - Elwynn Forest" -> 1).
function Chat:ChannelNumber(name, default)
	if GetChannelList then
		local list = { GetChannelList() }
		for i = 1, #list, 3 do
			local id, cname, off = list[i], list[i + 1], list[i + 2]
			if type(cname) == "string" and not off and cname:find("^" .. name .. "%f[%W]") then return id end
		end
	end
	return default
end

----------------------------------------------------------------------
-- Your own channels: communities, and ones made with /join
----------------------------------------------------------------------

-- A community's channel is called "Community:<club>:<stream>" -> its names, best first.
local function communityNames(raw)
	local names = {}
	pcall(function()
		local club, stream = raw:match("^Community:(%d+):(%d+)")
		local info = C_Club.GetClubInfo(club)
		local s = C_Club.GetStreamInfo(club, stream)
		-- Its main chat (type 0) goes by the community's name; others by their own.
		if s and s.name and s.streamType and s.streamType ~= 0 then
			names[1] = s.name
		else
			if info.shortName and info.shortName ~= "" then names[1] = info.shortName end
			names[#names + 1] = info.name
		end
	end)
	for i = #names, 1, -1 do
		if hidden(names[i]) or type(names[i]) ~= "string" or names[i] == "" then table.remove(names, i) end
	end
	return names
end

-- Channels you can see in a chat window. Add-ons join channels to talk to each
-- other; those aren't in any window, and your words shouldn't end up there.
local function channelsInWindows()
	if not GetChatWindowChannels then return nil end
	local seen = {}
	for i = 1, NUM_CHAT_WINDOWS or 10 do
		local list = { GetChatWindowChannels(i) }
		for j = 1, #list, 2 do
			if type(list[j]) == "string" then seen[list[j]:lower()] = true end
		end
	end
	return seen
end

local function isServers(raw)
	local info = C_ChatInfo and C_ChatInfo.GetChannelInfoFromIdentifier
	local ok, about = pcall(info, raw)
	if ok and type(about) == "table" and about.channelType then return about.channelType ~= 3 end  -- 3: made by a player
	for _, name in ipairs({ EnumerateServerChannels and EnumerateServerChannels() }) do
		if raw:lower():find(name:lower(), 1, true) == 1 then return true end
	end
	return raw:find(" %- ") ~= nil
end

-- -> { { number, raw, names }, ... }
function Chat:OwnChannels()
	if self.ownAt == GetTime() then return self.own end  -- asked several times a frame while the dial turns
	local own = {}
	self.own, self.ownAt = own, GetTime()
	if not GetChannelList then return own end
	local list, windows = { GetChannelList() }, nil
	for i = 1, #list, 3 do
		local number, raw, off = list[i], list[i + 1], list[i + 2]
		if not hidden(raw) and type(raw) == "string" and not off then
			if raw:find("^Community:") then
				local names = communityNames(raw)
				own[#own + 1] = { number = number, raw = raw, names = #names > 0 and names or { "Channel " .. number } }
			elseif not isServers(raw) then
				windows = windows or channelsInWindows() or {}
				if windows[raw:lower()] or not GetChatWindowChannels then
					own[#own + 1] = { number = number, raw = raw, names = { raw } }
				end
			end
		end
	end
	return own
end

local function joined(number)
	if not GetChannelList then return end
	local list = { GetChannelList() }
	for i = 1, #list, 3 do
		if list[i] == number then return list[i + 1] end
	end
end

local function channelColor(number)
	local info = ChatTypeInfo and ChatTypeInfo["CHANNEL" .. tostring(number)]
	if not info or not info.r then return "ffc0c0" end
	return ("%02x%02x%02x"):format(info.r * 255 + 0.5, info.g * 255 + 0.5, info.b * 255 + 0.5)
end

local function plain(s) return (s:lower():gsub("[^%w\128-\255]", "")) end

-- Does the text start with this name? "Moon well" and "Moonwell" are the same
-- to a listener. -> where the name ends
local function startsWith(text, name)
	name = plain(name)
	if name == "" then return end
	local at, got = 0, ""
	while #got < #name do
		at = at + 1
		if at > #text then return end
		got = got .. plain(text:sub(at, at))
		if name:sub(1, #got) ~= got then return end
	end
	if text:sub(at + 1, at + 1):find("[%w\128-\255]") then return end  -- only part of a word
	return at
end

function Chat:OwnChannelAt(text)
	local best, stop
	for _, ch in ipairs(self:OwnChannels()) do
		for _, name in ipairs(ch.names) do
			local at = startsWith(text, name)
			if at and at > (stop or 0) then best, stop = ch.number, at end
		end
	end
	return best, stop
end

local VERBS = { say = true, send = true, post = true, speak = true, talk = true, type = true, yell = true }
local INTO = { ["in"] = true, into = true, to = true, on = true }
local NUMBERS = { one = 1, two = 2, three = 3, four = 4, five = 5, six = 6, seven = 7, eight = 8, nine = 9, ten = 10 }

-- "Say in Moonwell, hi", "Moonwell, hi", "In channel six, hi" -> "/6 Hi". Only
-- the game knows your channels, so the app leaves these to us. nil: it isn't one.
function Chat:Spoken(text)
	local rest, into = text:match("^%s*(.*)$"), false
	local whisper = rest:match("^/w%s+(.*)$")  -- "Tell Moonwell ..." looked like a whisper
	if whisper then
		local who = whisper:match("^(%S+)")
		for _, tell in ipairs(self.tells) do
			if who and tell.target == who then return nil end  -- somebody really called that
		end
		rest, into = whisper, true
	else
		local function skip(words)
			local word, after = rest:match("^(%a+)[%s,]+(.*)$")
			if word and words[word:lower()] then rest = after return true end
		end
		local start = rest
		skip(VERBS)
		into = skip(INTO) or false
		if into then skip({ the = true }) else rest = start end
	end
	local number, stop = self:OwnChannelAt(rest)
	if not number and into and not whisper then
		local n, at = rest:match("^[Cc]hannel%s+(%w+)()")
		n = n and (tonumber(n) or NUMBERS[n:lower()])
		if n and joined(n) then number, stop = n, at - 1 end
	end
	if not number then return nil end
	local after = rest:sub(stop + 1)
	local word = after:match("^%s+(%a+)")
	if word and (word:lower() == "chat" or word:lower() == "channel") then
		after = after:gsub("^%s+%a+", "", 1)
	end
	-- Just the name, with no "in": only when you pause after it, like calling someone.
	if not into and not after:find("^[,.:;!%-]") then return nil end
	after = after:gsub("^[%s,.:;!%-]+", "")
	return "/" .. number .. " " .. after:sub(1, 1):upper() .. after:sub(2)
end

local TYPE_COLORS = {
	PARTY = "aaaaff", RAID = "ff7f00", INSTANCE_CHAT = "ff7f00", GUILD = "40ff40",
	SAY = "ffffff", YELL = "ff4040", WHISPER = "ff80ff", BN_WHISPER = "00faf6", REPLY = "ff80ff",
}
Chat.TYPE_COLORS = TYPE_COLORS
local TYPE_NAMES = {
	PARTY = "Party", RAID = "Raid", INSTANCE_CHAT = "Instance", GUILD = "Guild",
	SAY = "Say", YELL = "Yell",
}

-- Slash prefixes you can type (or say) at the start of a message.
local SLASH = {
	s = "SAY", say = "SAY",
	p = "PARTY", party = "PARTY",
	ra = "RAID", raid = "RAID",
	rw = "RAID_WARNING",
	i = "INSTANCE_CHAT", instance = "INSTANCE_CHAT", bg = "INSTANCE_CHAT",
	g = "GUILD", guild = "GUILD",
	o = "OFFICER", officer = "OFFICER",
	y = "YELL", yell = "YELL", sh = "YELL", shout = "YELL",
	e = "EMOTE", em = "EMOTE", me = "EMOTE", emote = "EMOTE",
}
local WHISPER = { w = true, whisper = true, t = true, tell = true, send = true }
local REPLY = { r = true, reply = true }

-- Everything to pick from: a place in CHANNELS, or one of your own channels by
-- its full name (its number can change).
function Chat:Choices()
	local list = {}
	for i = 1, #CHANNELS do list[i] = i end
	for _, ch in ipairs(self:OwnChannels()) do list[#list + 1] = ch.raw end
	return list
end

function Chat:NextChannel(current)
	local list = self:Choices()
	for i, choice in ipairs(list) do
		if choice == current then return list[i % #list + 1] end
	end
	return list[1]
end

local function ownNumber(self, raw)
	if type(raw) ~= "string" then return end
	for _, ch in ipairs(self:OwnChannels()) do
		if ch.raw == raw then return ch.number end
	end
end

-- -> chatType, target (target: a channel's number)
function Chat:ChannelAt(index)
	local own = ownNumber(self, index)
	if own then return "CHANNEL", own end
	local ch = CHANNELS[index] or CHANNELS[1]
	if ch.chatType == "CHANNEL" then
		return "CHANNEL", self:ChannelNumber(ch.channel, ch.default)
	elseif ch.reply then
		return self:ReplyTo()
	end
	return ch.chatType
end

-- Where "Auto" sends right now.
function Chat:AutoType()
	if IsInGroup(LE_PARTY_CATEGORY_INSTANCE) then return "INSTANCE_CHAT" end
	if IsInRaid() then return "RAID" end
	if IsInGroup() then return "PARTY" end
	return "SAY"
end

function Chat:ChannelLabel(index)
	local own = ownNumber(self, index)
	if own then
		local name, color = self:FaceName("CHANNEL", own)
		return "|cff" .. color .. name .. "|r"
	end
	local ch = CHANNELS[index] or CHANNELS[1]
	if ch.reply then
		local who = self:ReplyName()
		return "|cff" .. ch.color .. "Reply" .. (who and (": " .. who) or "") .. "|r"
	end
	if ch.chatType then
		return "|cff" .. ch.color .. ch.label .. "|r"
	end
	local auto = self:AutoType()
	return "Auto: |cff" .. TYPE_COLORS[auto] .. TYPE_NAMES[auto] .. "|r"
end

-- "/p hi" -> "hi", "PARTY". Returns msg, chatType, target  or nil, error.
function Chat:Parse(text, chatType, target)
	local cmd, rest = text:match("^/(%S+)%s*(.*)$")
	if not cmd then
		if chatType then return text, chatType, target end
		return text, self:AutoType()
	end
	cmd = cmd:lower()
	if cmd == "general" or cmd == "gen" then
		return rest, "CHANNEL", self:ChannelNumber("General", 1)
	elseif cmd == "trade" then
		return rest, "CHANNEL", self:ChannelNumber("Trade", 2)
	elseif SLASH[cmd] then
		return rest, SLASH[cmd]
	elseif WHISPER[cmd] then
		local name, msg = rest:match("^(%S+)%s+(.+)$")
		for _, tell in ipairs(self.tells) do  -- a name of two words
			local who = tell.kind == "WHISPER" and tell.target
			if who and who:find(" ") and rest:sub(1, #who + 1) == who .. " " then name, msg = who, rest:sub(#who + 2) end
		end
		if not name then return nil, "Whisper like this: /w Name message" end
		if name:find("#") then
			local id = friendByTag(self, name)
			if not id then return nil, "No friend called " .. name .. " is online." end
			return msg, "BN_WHISPER", id
		end
		return msg, "WHISPER", name
	elseif REPLY[cmd] then
		return rest, self:ReplyTo()
	elseif tonumber(cmd) then
		return rest, "CHANNEL", tonumber(cmd)
	end
	local own, stop = self:OwnChannelAt(cmd)  -- "/moonwell hi"
	if own and stop == #cmd then return rest, "CHANNEL", own end
	return nil, "Only chat commands like /p /ra /g /s /1 /w work from the controller keyboard."
end

-- A kind of chat for the dial -> name, color, small line above it.
function Chat:FaceName(kind, target)
	local color, name = TYPE_COLORS[kind] or "ffc0c0", TYPE_NAMES[kind]
	if kind == "WHISPER" or kind == "BN_WHISPER" then
		for _, tell in ipairs(self.tells) do
			if tell.kind == kind and tell.target == target then return tell.name, color, "Reply" end
		end
		return kind == "WHISPER" and tostring(target) or self.friendNames[target] or "Friend", color, "Whisper"
	elseif kind == "REPLY" then
		return "Reply", color
	elseif kind == "CHANNEL" then
		color = channelColor(target)
		for _, ch in ipairs(self:OwnChannels()) do
			if ch.number == target then return ch.names[1], color, "/" .. target end
		end
		local raw = joined(target)
		name = type(raw) == "string" and not hidden(raw) and raw:match("^(.-) %- ") or raw or ("channel " .. tostring(target))
		for _, ch in ipairs(CHANNELS) do
			if ch.channel and self:ChannelNumber(ch.channel, ch.default) == target then name = ch.label end
		end
	end
	return name or (kind:sub(1, 1) .. kind:sub(2):lower():gsub("_", " ")), color
end

-- Where a message would go, as a colored name ("Party", "Thrall").
function Chat:Destination(text, chatType, channelTarget)
	local msg, kind, target = self:Parse(text, chatType, channelTarget)
	if not msg then return "nobody" end
	local name, color = self:FaceName(kind, target)
	return "|cff" .. color .. name .. "|r"
end

local MACRO_PREFIX = {
	SAY = "/s ", YELL = "/y ", PARTY = "/p ", RAID = "/ra ", RAID_WARNING = "/rw ",
	INSTANCE_CHAT = "/i ", GUILD = "/g ", OFFICER = "/o ", EMOTE = "/e ",
}

-- The same message as a macro line ("/s hello"), for sending through a
-- player-pressed secure button. Returns macro or nil, error.
function Chat:MacroFor(text, chatType, channelTarget)
	local msg, kind, target = self:Parse(text, chatType, channelTarget)
	if not msg then return nil, kind end
	if not msg:find("%S") then return nil, "Nothing to send." end
	local prefix
	if kind == "REPLY" then
		prefix = "/r "
	elseif kind == "WHISPER" and not target:find(" ") then  -- (else WoW can't tell where the name ends)
		prefix = "/w " .. target .. " "
	elseif kind == "CHANNEL" then
		prefix = "/" .. target .. " "
	else
		prefix = MACRO_PREFIX[kind]
	end
	if not prefix then return nil, "Can't send to " .. tostring(kind) .. "." end
	return (prefix .. msg):sub(1, 255)
end

local function inLockdown()
	local f = C_ChatInfo and C_ChatInfo.InChatMessagingLockdown
	if not f then return false end
	local ok, locked = pcall(f)
	return ok and locked
end

-- Send a message. Returns true, or false + a message for the player.
function Chat:Send(text, chatType, channelTarget)
	local msg, kind, target = self:Parse(text, chatType, channelTarget)
	if not msg then return false, kind end
	if not msg:find("%S") then return false, "Nothing to send." end

	if inLockdown() then
		return false, "WoW blocks add-on chat during boss fights and Mythic+. Your message is kept; send it after the fight."
	end
	if (kind == "SAY" or kind == "YELL") and not IsInInstance() then
		return false, "Outdoors, WoW only lets add-ons use Party, Raid, Guild or whispers, not Say/Yell. Change channel with "
			.. ns.ActionButtonIcon("CHANNEL", 14) .. "."
	end

	if kind == "REPLY" then
		return false, "WoW won't say who whispered you right now. Try again after the fight."
	elseif kind == "BN_WHISPER" then
		local whisper = (C_BattleNet and C_BattleNet.SendWhisper) or BNSendWhisper
		local ok, err = pcall(whisper, target, msg)
		if not ok then return false, "Couldn't send: " .. tostring(err) end
		return true
	end

	local send = (C_ChatInfo and C_ChatInfo.SendChatMessage) or SendChatMessage
	local ok, err = pcall(send, msg, kind, nil, target)
	if not ok then return false, "Couldn't send: " .. tostring(err) end
	return true
end
