-- What's new after an update, and a word when the app or the add-on is behind.
--
-- An add-on can't go online. The app looks for new versions and leaves a note in
-- AppInfo.lua, which WoW reads when it loads us: ns.app = { version, latest, news }.

local _, ns = ...
local News = {}
ns.News = News

-- Newest first. app: only with the app of that version, so missing with an older one.
News.versions = {
	{ "0.14.0",
		{
			"A new voice bar: your mascot yells while you talk, and columns jump with your voice",
			"The chat dial: turn it with the D-pad to choose who hears you, your own channels too",
			"D-pad right on the dial: friends who are online. Pick one and say hey",
			"Punctuation: it guesses, or you say it (Settings > Voice)",
			"Double-tap the talk button to cancel",
		},
		app = {
			"No more long waits for your words on a busy PC",
			"Live voice columns, punctuation and canceling",
			"One tap sends, even with a reply open",
		} },
	{ "0.13.0",
		{
			"Voice is nearly 5x faster, and works while you're still talking",
			"Talk and send while you fight",
			"Tap to talk, tap to send",
		},
		app = { "Voice nearly 5x faster: about 0.6 seconds, was 3" } },
}
local MOST = 5  -- bullets

local function parts(v)
	local a, b, c = tostring(v or ""):match("(%d+)%.(%d+)%.?(%d*)")
	return (tonumber(a) or 0) * 1e6 + (tonumber(b) or 0) * 1e3 + (tonumber(c) or 0)
end

function News.Newer(a, b) return parts(a) > parts(b) end

function News:Version()
	local get = C_AddOns and C_AddOns.GetAddOnMetadata
	return get and get("Comunimate", "Version") or self.versions[1][1]
end

local function bullets(list)
	for i = 1, math.min(#list, MOST) do
		DEFAULT_CHAT_FRAME:AddMessage("   |cffffd100\226\128\162|r " .. list[i])
	end
end

function News:Show()
	ns:Print("version |cffffd100" .. self.versions[1][1] .. "|r. What's new:")
	bullets(self.versions[1][2])
end

-- The app is older than this add-on. version: nil if it's too old to tell us.
function News:OldApp(version)
	if self.told then return end
	self.told = true
	local missing = {}
	for _, v in ipairs(self.versions) do
		if News.Newer(v[1], version) then
			for _, line in ipairs(v.app or {}) do missing[#missing + 1] = line end
		end
	end
	ns:Print("|cffff9900your Comunimate app" .. (version and (" (" .. version .. ")") or "") .. " is older than this add-on ("
		.. self:Version() .. ").|r Voice may not work right." .. (#missing > 0 and " Update it to get:" or ""))
	bullets(missing)
	ns:Print("type |cffffd100/cm update|r for the download link.")
end

-- first: this version of the add-on just arrived. login: not a /reload.
function News:Check(first, login)
	if first then self:Show() end
	if not (first or login) then return end
	local app, mine = ns.app, self:Version()
	if not app then return end
	if app.latest and News.Newer(app.latest, mine) then
		local again = ns.db.toldAbout == app.latest
		ns.db.toldAbout = app.latest
		self.told = true
		local news = not again and app.news or {}
		ns:Print("|cffff9900version " .. app.latest .. " is out|r (you have " .. mine .. ")." .. (#news > 0 and " Update to get:" or ""))
		bullets(news)
		ns:Print("type |cffffd100/cm update|r for the download link.")
	elseif News.Newer(mine, app.version) then
		self:OldApp(app.version)
	end
end

-- The app pressed one of its keys, so it's running. If it left no note, it's from before 0.14.
function News:HeardApp()
	if not ns.app then self:OldApp(nil) end
end

local events = CreateFrame("Frame")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
events:SetScript("OnEvent", function(self, event, login)
	self:UnregisterEvent(event)
	local mine = News:Version()
	local first = ns.db.seenVersion ~= mine and not ns.freshInstall
	ns.db.seenVersion = mine
	-- After the other add-ons have said hello, or it scrolls away.
	C_Timer.After(6, function() News:Check(first, login) end)
end)
