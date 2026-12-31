# Comunimate

**Chat in World of Warcraft: Forever with just a controller, or just your voice.**

- **Split on-screen keyboard.** Each stick steers a ring over its half of the keys; L2 / R2 type. WoW-aware word suggestions (LFM, OOM, Molten Core...) that learn how you talk.
- **Swipe typing.** Hold L2, trace a word with the stick, let go. It guesses the word live as you trace (10,000-word dictionary plus WoW terms), adds spaces, capitals and apostrophes for you, and leaves a glowing trail in the color you pick.
- **Talk instead of typing.** Tap the mic button (or any button or key you choose), speak, tap again. **Keep running and fighting the whole time.** Your words appear in a small bar, with punctuation, and one more tap sends them. Speech recognition runs **on your PC**; your voice is never sent online.
- **Pick the channel by voice.** "Say in party chat, we need a tank" goes to party. Works for say, yell, party, raid, instance, guild, general and trade, and "Reply, on my way" whispers back to whoever whispered you last.
- **The chat dial.** A wheel on the bar shows who gets your message. It picks Reply when someone whispered you and your team when you're in one; turn it with the D-pad for anything else, your own communities and `/join` channels too.
- **Say hey first.** D-pad right slides out your friends who are online, Battle.net included. Pick one and talk.
- **A mascot that reacts. Any race, Horde, Alliance or Skyborne, male or female, in Cute, Epic or Anime style. Calm while you're quiet, shouting while you talk.
- **Full settings window** you can drive with the controller: remap every button, sizes, stick feel, voice options.

PlayStation, Xbox and Steam controllers are supported, with the right button icons for each.

---

## Install

1. Download **`Comunimate-Setup-<version>.exe`** from the [Releases page](https://github.com/ClobberSoft/Comunimate/releases).
2. Run it. Windows may say *"Windows protected your PC"* because the installer isn't code-signed yet. Click **More info → Run anyway**.
3. That's it. The installer:
   - adds the Comunimate helper to your tray (it starts with Windows and sleeps until WoW is running)
   - finds WoW: Forever and installs the add-on for you
   - downloads the voice model once (about 500 MB)

Then start WoW. If it's already running, type `/reload`.

Only want the keyboard (no voice)? Download **`Comunimate-addon-<version>.zip`** instead and unzip the `Comunimate` folder into `World of Warcraft\_forever_\Interface\AddOns`. Full guide: [wiki → Installation](https://github.com/ClobberSoft/Comunimate/wiki/Installation).

No admin rights needed. Uninstall from Windows Settings → Apps.

## Use it

| Do this | Get this |
|---|---|
| **L1 + R1 + D-Down** | The full keyboard |
| **Tap the mic button**, talk, tap again (or hold it while you talk) | A small bar with your words. Tap once more to send. You can keep playing the whole time |
| **Double-tap the mic button** | Cancel |
| **D-pad up / down**, while the bar is up | Turn the chat dial |
| **D-pad right**, while the bar is up | Friends who are online: Cross picks one, D-pad left goes back |
| **Touch pad** (View on Xbox) | Give the controller back to the game, or take it again |
| **Click your mascot** | Settings |
| `/cm` / `/cm options` | Keyboard / settings |

On the keyboard (PlayStation names, all remappable):

| Button | Does |
|---|---|
| Left / right stick | Move the ring over that half of the keys |
| L2 / R2 | Type the key under the left / right ring |
| Cross | Space |
| Square | Delete (hold to repeat) |
| Triangle | Use the highlighted word suggestion |
| D-Left / D-Right | Pick a suggestion |
| L1 | Shift · D-Up: Caps lock · R1: numbers and symbols |
| D-Down | Channel (Auto, Party, Raid, Instance, Guild, Say, Yell, General, Trade, Reply) |
| Options | Send |
| Circle | Close |

### Swipe typing

Settings → Sticks → Stick style → **Swipe**. One keyboard, one ring (either stick moves it):

- **Hold L2 or R2**, trace through the word's letters, **let go**. The best guess floats over the ring while you trace.
- **D-Left / D-Right** swaps in the other guesses. A **quick press** without moving types one key (names, `gg`, `, . ?`).
- Trail: Light, Dots or Off, in eight colors (or your class color).

More in the [wiki](https://github.com/ClobberSoft/Comunimate/wiki/Swipe-Typing).

### Voice tips

- Start with the channel: *"Say in raid chat, pull in five"* → `/ra Pull in five`, or *"Whisper Thrall, are you coming?"*
- Keyboard players: set a **talk key** (F9, a mouse side button...) in Settings → Voice.
- Right-click the orc in your system tray for the microphone, auto-send, and other options.

### Good to know

- WoW doesn't let add-ons send chat during boss fights and Mythic+. Your message is kept, so send it afterwards.
- The helper only listens while you hold the talk button, and only types into WoW when WoW is the window in front.
- It asks GitHub at most twice a day if there's a new version, and never installs anything by itself. More in the [wiki](https://github.com/ClobberSoft/Comunimate/wiki/Installation).

---

## For developers

```
Comunimate/         the WoW add-on (Lua). Copy this folder to Interface\AddOns to use it alone.
ComunimateVoice/    the Windows helper: tray app, speech-to-text, controller, installer build
tools/              icon, banner and mascot art pipelines
art/                art guide, banner source, mascot roster (source PNGs)
```

**Setup** (Windows, Python 3.12):

```powershell
powershell -ExecutionPolicy Bypass -File ComunimateVoice\setup.ps1
```

**Build the installer** (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```powershell
powershell -ExecutionPolicy Bypass -File ComunimateVoice\build.ps1
```

The version comes from `## Version:` in `Comunimate/Comunimate.toc`. Output: `release/Comunimate-Setup-<version>.exe`.

**Word list and swipe:** `tools/make_words.py` rebuilds `Comunimate/Words.lua`. `tools/test_swipe.py` runs the add-on's swipe code against simulated stick traces and reports accuracy.

**Tests:** `tools/test_updates.py` (what's new), `tools/test_talk.py` (talk button), `tools/test_voice_bar.py` (the add-on in a stand-in for WoW) and `tools/test_combo.py` (chat combo).

**Art:** see [art/ART_GUIDE.md](art/ART_GUIDE.md). New mascot pictures go through `tools/mascot_art.py import <folder>`, and a new banner through `tools/make_header.py`.

## Support

Comunimate is free. If it makes your game better, you can [buy me a coffee on Ko-fi](https://ko-fi.com/clobbersoft). Thank you!

## License

Code: MIT. Artwork: © ClobberSoft, for use with Comunimate. See [LICENSE](LICENSE).

Comunimate is a fan project and is not affiliated with or endorsed by Blizzard Entertainment. World of Warcraft is a trademark of Blizzard Entertainment, Inc.
