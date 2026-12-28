# Voice

Talk instead of typing. Needs the Comunimate helper (installed by the [installer](Installation); the orc in your system tray).

## Talking

1. **Tap the talk button** (the PS5 mic button by default). A small bar appears with a mic that pulses while it listens.
2. **Talk.** Keep running, fighting and using menus: the bar never touches the controller.
3. **Tap again** when you're done. Your words appear in the bar.
4. **Tap once more to send.** The bar shows where it's going (Party, Raid...).

You can also **hold** the button while you talk and let go when you're done.

While your words are on the bar you can also:

- **Hold** the talk button to add more.
- Press **L1 + R1 + D-Down** to edit them on the full keyboard (out of combat).
- **Right-click** the bar to throw them away, or just wait: they go away after 20 seconds.

If the full keyboard is already open, your words go straight into it.

**During boss fights and Mythic+** WoW doesn't let any add-on send chat. Your words stay on the bar so you can send them afterwards.

## Tap, hold, check, send

Settings → Voice. Type **`/reload`** after changing these.

- **Talk button works by:** **Tap or hold** (default), **Tap** (a long press doesn't stop it), or **Hold** (walkie-talkie style).
- **When you're done talking:** **Check first** (default: see your words, tap to send) or **Send right away**.

## Picking the channel by voice

Start with the channel:

| You say | Gets sent |
|---|---|
| "Say in party chat, we need a tank" | `/p We need a tank` |
| "Say in raid chat, pull in five" | `/ra Pull in five` |
| "Say in guild chat, gz on the ding" | `/g Gz on the ding` |
| "Say in say chat, hello everyone" | `/s Hello everyone` |
| "Say in yell chat, run!" | `/y Run!` |
| "Say in general chat, anyone want to group?" | `/general Anyone want to group?` |
| "In trade, WTS linen cloth" | `/trade WTS linen cloth` |
| "Whisper Thrall, are you coming?" | `/w Thrall Are you coming?` |
| "Say in reply, on my way" | `/r On my way` (to whoever whispered you last) |
| "Reply, sure thing" | `/r Sure thing` |

The short form "In party, ..." works too. Instance and officer chat work the same way.

It also tidies WoW words: "L F M" → **LFM**, "out of mana" → **OOM**, "D P S" → **DPS**.

## Choosing your talk button or key

Settings → Voice:

- **Talk button (controller):** pick any button. Comunimate claims it, so it no longer does its normal game action (in Forever the mic button would otherwise open your bags).
- **Talk key (keyboard or mouse):** for keyboard players. F9 or a mouse side button works well. Avoid letters and Ctrl/Shift/Alt.

After changing either, type **`/reload`** once. WoW only saves settings on reload or logout, and that's when the helper reads them.

## Bar or full keyboard?

Settings → Voice → **While you talk, show:** **Small bar** (default) or **Keyboard**. The keyboard uses the sticks and buttons, so in combat you always get the bar.

Size and place the bar in Settings → **Voice bar**.

## Privacy

- Speech recognition runs **on your PC** (the Whisper "small.en" model). Nothing you say is sent anywhere.
- The helper only keeps audio **while it's listening** (40 seconds at most), and only types into WoW **while WoW is the window in front**.
- Windows shows the microphone in use while WoW is running, because the mic stays open so your first word isn't cut off.

## The tray icon

The orc next to your clock is the helper:

- **Whistling orc on green:** ready, not listening.
- **Yelling orc on red:** listening.
- Hover for details (waiting for WoW, getting ready...).

Right-click for: **Start with Windows**, **Reinstall WoW add-on**, **Open settings file**, **Open log**, **Quit**.

## Helper settings file

Right-click the orc → **Open settings file** (`config.json`). Useful entries:

| Setting | What it does |
|---|---|
| `microphone` | `null` = Windows default, or a microphone's name or number |
| `model` | `base.en` (faster), `small.en` (default), `medium.en` (most accurate, slower) |
| `device` / `compute_type` | `cuda` / `float16` to use an NVIDIA graphics card |
| `cpu_threads` | Processor threads for recognition (default 4) |
| `vocabulary` | Words that help recognition (names, places) |
| `replacements` | Spoken phrase → typed text, e.g. `"out of mana": "OOM"` |
| `beep` / `rumble` | Sound / controller vibration when listening starts and stops |

Quit and restart the helper (right-click → Quit, then start Comunimate from the Start menu) after editing.
