# Pen 11 User Guide

> **Audience:** Everyday users (teachers, presenters, students, designers, and drawing-tablet owners)  
> **Version:** v2.4.0 (`2027-01-02`)  
> **Platform:** Windows 10 & Windows 11  
> **Last verified against source:** 2027-01-02 (`main.py`, `storage.py`, `process_manager.py`)  
> **Source of truth:** If a shortcut has been customized in **Settings & Shortcuts...**, your saved bindings override the defaults listed below.  
> **Looking for developer docs?** See [PEN11_NOTION_GUIDE.md](PEN11_NOTION_GUIDE.md).

---

## Table of Contents

1. [What Pen 11 Does](#1-what-pen-11-does)
2. [Getting Started in 60 Seconds](#2-getting-started-in-60-seconds)
3. [The Floating Toolbar at a Glance](#3-the-floating-toolbar-at-a-glance)
4. [Everyday Tasks (How-To Guides)](#4-everyday-tasks-how-to-guides)
5. [Using a Drawing Tablet (Gaomon, Wacom, Huion)](#5-using-a-drawing-tablet-gaomon-wacom-huion)
6. [Keyboard Shortcuts Reference](#6-keyboard-shortcuts-reference)
7. [Customizing Settings & Shortcuts](#7-customizing-settings--shortcuts)
8. [Troubleshooting & FAQ](#8-troubleshooting--faq)
9. [Where Pen 11 Stores Files & How to Reset](#9-where-pen-11-stores-files--how-to-reset)
10. [Keeping This Guide Up to Date](#10-keeping-this-guide-up-to-date)

---

## 1. What Pen 11 Does

**Pen 11** lets you draw, highlight, add clean shapes, and move or resize sketches directly on top of any Windows app—slides, browsers, PDFs, code editors, or video calls.

- **Portable or installed:** Run the standalone `Pen 11.exe`, or install per-user with the Pen 11 setup program. Installation does not add a Windows startup entry.
- **Doesn't interrupt your work:** Pen 11 normally stays non-activating so typing, slide navigation, and menus in apps underneath keep working. If it detects a supported tablet driver, it can enable Tablet Profile Mode so that driver recognizes Pen 11; an explicit preference to keep this off is respected.
- **Hidden from screen capture tools where supported:** Floating controls and panels use Windows display exclusion (`WDA_EXCLUDEFROMCAPTURE`) so they stay out of your recordings and screen shares where supported by Windows 10/11.
- **Saves your preferences automatically:** Colors, brush sizes, default shape, toolbar position, and custom shortcuts persist between launches.

---

## 2. Getting Started in 60 Seconds

1. **Launch Pen 11:** Double-click the portable `Pen 11.exe`, or open the installed copy from the Start Menu. The floating toolbar appears on screen and a **Pen 11 icon** appears in the Windows notification area (system tray, near the clock).
   - *Tip:* If you accidentally launch Pen 11 a second time, it safely wakes up the running copy instead of opening duplicates.
2. **Start drawing:** The **Pen** tool is selected automatically—just drag with your mouse or stylus anywhere on screen.
3. **Switch to clicking apps underneath:** Press **`Ctrl+Shift+2`** (Cursor Mode). Your drawings stay visible on screen while your clicks go straight through to buttons, links, and slides underneath.
4. **Hide everything for a clean screen:** Press **`Ctrl+Shift+1`**. Your drawings hide and the toolbar shrinks into a tiny draggable pill. Press **`Ctrl+Shift+1`** again to bring everything back.
5. **Quit when finished:** Press **`Ctrl+Q`**, or right-click the **Pen 11 tray icon → Exit (Ctrl+Q)**.

---

## 3. The Floating Toolbar at a Glance

You can reposition the toolbar by dragging the **grip handle at the top** or any empty space on it. Its position is saved automatically.

| Control | What It Does |
| :--- | :--- |
| **Top Grip Handle** | Drag to move the toolbar anywhere on your primary display. |
| **🐵 / 🙈 Canvas Toggle** | Shows **`🐵`** when canvas is active and **`🙈`** when hidden. Click once to close or reopen the canvas (collapses toolbar to an `80 px` normal / `64 px` compact / `48 px` ultra pill). |
| **🐒 Cursor Mode** | Direct one-click toggle (highlighted when active, normal when inactive). Hides automatically and is disabled while the canvas is closed. |
| **↖️ Select** | Click or lasso existing drawings to move, resize, rotate, recolor, or delete them. |
| **Pen** *(Hold 400 ms for sizes)* | Freehand ink (`1–30 px`, default `5 px`). |
| **Highlighter** *(Hold 400 ms for sizes)* | Semi-transparent marker (`5–80 px`, default `25 px`). |
| **Eraser** *(Hold 400 ms for sizes)* | Removes strokes you rub across (`10–100 px`, default `40 px`). |
| **Shapes** | Opens the 6-shape picker: **Line**, **Arrow**, **Rectangle**, **Rounded Rectangle**, **Circle**, and **Triangle**. |
| **🎨 Color Palette** | Opens the 12-color swatch grid (`Ctrl+P`). |
| **⬜ / ⬛ / 🖥️ Background** | Cycles **Clear Screen → Whiteboard → Blackboard** (`Ctrl+B`). |
| **🗑️ Clear Screen** | Wipes all drawings on screen (`Ctrl+Shift+C`). You can bring them back with `Ctrl+Z`. |
| **`i` Help Button** | Opens the quick-reference instructions & shortcuts panel inside the app. Click `✕` to close. |

> **Compact Pill Mode & Adaptive Layout:** When hidden (`Ctrl+Shift+1`), only the grip handle and the `🙈` button remain visible as a compact pill. Cursor Mode (`Ctrl+Shift+2`) is completely disabled while hidden—click `🙈` (or press `Ctrl+Shift+1`, `Ctrl+1`, `Ctrl+2`, `Ctrl+3`, or `Ctrl+Alt+S`) to reopen the canvas. To keep the toolbar slim on high-DPI and small screens, it auto-scales between **Normal**, **Compact**, and **Ultra** density tiers, and Undo lives on **`Ctrl+Z`** rather than a separate toolbar button.

---

## 4. Everyday Tasks (How-To Guides)

### Draw, Highlight, and Erase
- Choose **Pen** (`Ctrl+1`), **Highlighter** (`Ctrl+2`), or **Eraser** (`Ctrl+3`). Pen 11 uses a **non-trailing hardware WDDM cursor** (size-matched up to `64×64` physical pixels) so the pointer keeps pace with rapid mouse or stylus strokes.
- Press and hold the toolbar button for **400 ms** to pick from 6 quick size presets (**Mini**, **Small**, **Medium**, **Big**, **Large**, **Maximum**).
- To resize smoothly while working:
  - Hold **`Shift` + Mouse Wheel** (works for Pen, Highlighter, Eraser, and Shapes), or
  - Press **`Ctrl+]` / `Ctrl+[`** (hold down to repeat: Pen/Shape ±1 px, Highlighter ±5 px, Eraser ±10 px).

### Use the Color Palette (Docked or Floating)
- Press **`Ctrl+P`** or click **🎨** to open the 12-color palette.
- Drag the palette **away (> 35 px)** to float it anywhere independently (its detached spot stays put when hiding/showing the canvas).
- Drag it back near the **🎨** button (**≤ 35 px**) to re-dock it, or close and reopen it to snap it back beside the toolbar.
- Picking a color while strokes are selected recolors **only those selected strokes** without changing your saved Pen or Highlighter color.

### Draw Clean Shapes
1. Click the **Shapes** button and select **Line**, **Arrow**, **Rectangle**, **Rounded Rectangle**, **Circle**, or **Triangle**.
2. Drag across the screen to place the shape.
3. Hold **`Shift` while dragging** for neat geometry:
   - **Line / Arrow:** Snaps to clean `45°` angles.
   - **Rectangle / Rounded Rectangle / Circle:** Locks to a perfect square or circle (`1:1`).
   - **Triangle:** Draws a `90°` right triangle (instead of the default isosceles triangle).
4. Hollow shapes (like rectangles and circles) are **outline-only** when selecting or erasing—clicking or rubbing inside empty space won't accidentally grab or delete them.

### Use Whiteboard or Blackboard Mode
- Press **`Ctrl+B`** or click the background button to cycle:
  **Transparent Screen → Whiteboard (`#FFFFFF`) → Blackboard (`#222222`)**
- To switch directly into a Whiteboard or Blackboard from **Cursor Mode**, click the background button on the toolbar (while drawing, **`Ctrl+B`** cycles boards; when the canvas is hidden via **`Ctrl+Shift+1`**, reopen it first with **`🙈`** or **`Ctrl+Shift+1`**).
- Switching into **Cursor Mode** (`Ctrl+Shift+2`) automatically clears the Whiteboard/Blackboard back to transparent so you can see the apps underneath.

### Move, Resize, Rotate, and Delete Existing Drawings
1. Switch to **Select** (`Ctrl+Alt+S` or click `↖️`).
2. **Click** a stroke (or **drag a lasso loop** around several strokes) to select them.
   - Hold **`Shift` + Click / Lasso** to add more strokes to your selection.
3. Once selected, a dashed frame appears around the outer edge of the ink (dragging uses a HiDPI cached preview with zero-flicker panel layering for smooth moves even with many strokes):
   - **Move:** Drag anywhere inside the box.
   - **Resize:** Drag any corner or side handle. Hold **`Shift`** to keep proportions locked.
   - **Line thickness while resizing:** By default, lines keep a **fixed thickness**. Hold **`Alt` while dragging a resize handle** to temporarily scale line thickness proportionally (or flip the default in **Tray → Scale Stroke Width on Resize**).
   - **Rotate:** Drag the circular rotation handle above the box. Hold **`Shift`** to snap in `15°` steps.
   - **Recolor:** Pick a swatch from the **🎨 Color Palette**.
   - **Delete:** Click the **×** badge on the selection box, or press **`Delete` / `Backspace`**.
   - **Cancel / Deselect:** Press **`Esc`** once to cancel an in-progress drag or lasso; press **`Esc`** again to clear the selection.

### Undo and Redo History
- **Undo:** `Ctrl+Z` (up to **5,000** actions).
- **Redo:** `Ctrl+Y` or `Ctrl+Shift+Z`.
- **Undo Clear Screen:** Accidentally cleared everything with `Ctrl+Shift+C`? Press `Ctrl+Z` to restore it (Pen 11 keeps up to **10** full-screen clear snapshots).

---

## 5. Using a Drawing Tablet (Gaomon, Wacom, Huion)

Pen 11 includes native stylus support designed for graphics tablets such as **Gaomon M1230**, Wacom, and Huion:

- **Pressure sensitivity:** Pressing lightly draws thinner lines; pressing firmly draws thicker lines. Slow, delicate strokes are preserved smoothly.
- **Flip-to-erase:** Flip your stylus over to its eraser end and Pen 11 automatically switches to the **Eraser**. Flip back to immediately return to your previous tool.
- **In-process stylus barrel buttons (`Button 1` & `Button 2`):** Pen 11 tracks hover and tip-down barrel buttons directly (`WA_TabletTracking`), so side buttons work instantly without needing OS keyboard shortcuts or blocking other apps:
  - **Defaults:** **Button 1** holds **Eraser** (`Hold: Eraser (release restores)` — shown as `Eraser (hold)` in the **`i` Help window**) — including releasing mid-stroke cleanly after the tip lifts — and **Button 2** triggers **Undo** (`Tap: Undo`).
  - **Mouse-emulated fallback:** If your tablet driver sends **Right Click** (`Button 1`) or **Middle / Back / Forward Click** (`Button 2`), those trigger the exact same configured actions.
  - **Customize anytime:** Open **Tray → Settings & Shortcuts...** to assign either button to `Disabled (Pass Through)`, `Hold: Eraser (release restores)`, `Hold: Highlighter (release restores)`, `Hold: Select / Lasso (release restores)`, `Tap: Toggle Eraser / Previous`, `Tap: Undo`, `Tap: Redo`, `Tap: Toggle Color Palette`, or `Tap: Clear Screen`.

### Hybrid Tablet Setup (Recommended for Gaomon M1230 & Express Keys)
1. **Stylus barrel buttons (`Button 1` / `Button 2`):** Leave mapped to standard Pen/Right Click (`Button 1`) and Middle Click (`Button 2`) in your tablet driver, and pick their Pen 11 actions directly inside **Tray → Settings & Shortcuts...**.
2. **Tablet Express Keys -> Standalone `F13–F24`:** In your tablet driver, map express keys (or dial shortcuts) to unused **`F13–F24`** keys (for example `F13` for Pen, `F14` for Highlighter, `F15` for Color Palette, `F16` for Whiteboard, `F17` for Cursor Mode), then bind those exact `F13–F24` keys in **Settings & Shortcuts...**. Standalone `F13–F24` require no modifier keys and never clash with browsers, Word, or IDEs.
3. **Tablet Profile Mode (Activate on Draw):** Most tablet drivers choose a per-app profile by checking the **active foreground window**. Pen 11 automatically detects supported Gaomon, Wacom, and Huion drivers and enables this mode on launch unless you have explicitly turned it off before. You can also change the setting in the tray menu or **Settings & Shortcuts...**. When enabled, Pen 11 stays foreground-active while drawing and using `Undo`/`Redo` or `Select`; Cursor Mode and hiding the canvas end that behavior. Leave it off if you prefer Pen 11 never to take keyboard focus from other apps.

---

## 6. Keyboard Shortcuts Reference

### Switching Tools & Visibility
| Default Shortcut | Action | Works in Cursor Mode? |
| :--- | :--- | :--- |
| `Ctrl+1` | Switch to **Pen** (also shows canvas if hidden) | Yes (unless **Safe Mode** is enabled) |
| `Ctrl+2` | Switch to **Highlighter** (also shows canvas if hidden) | Yes (unless **Safe Mode** is enabled) |
| `Ctrl+3` | Switch to **Eraser** (also shows canvas if hidden) | Yes (unless **Safe Mode** is enabled) |
| `Ctrl+Alt+S` | Switch to **Select / Lasso** (also shows canvas if hidden) | Always yes |
| `Ctrl+Shift+2` | Toggle **Cursor Mode** (clicks pass through; ink stays visible) | Disabled while canvas is hidden |
| `Ctrl+Shift+1` | **Hide / Show Canvas** (collapses toolbar to a pill) | Always yes |
| `Ctrl+Q` | **Quit Pen 11** cleanly | Yes (unless **Safe Mode** is enabled) |

### Drawing, History & Navigation (Active While Drawing)
| Default Shortcut | Action |
| :--- | :--- |
| `Ctrl+Z` | **Undo** last action (up to 5,000 steps) |
| `Ctrl+Y` or `Ctrl+Shift+Z` | **Redo** undone action |
| `Ctrl+P` | Toggle **Color Palette** |
| `Ctrl+B` | Cycle **Transparent → Whiteboard → Blackboard** |
| `Ctrl+Shift+C` | **Clear Screen** (undoable with `Ctrl+Z`) |
| `Shift + Mouse Wheel` | Smoothly **resize** Pen, Highlighter, Eraser, or Shape |
| `Ctrl+]` / `Ctrl+[` | **Increase / decrease** brush size (hold to repeat) |

### In Select Mode & Shape Tool
| Input | Action |
| :--- | :--- |
| `Shift + Drag` (Shape tool) | Lock `1:1` square/circle, `90°` right triangle, or `45°` line/arrow |
| `Shift + Click / Lasso` (Select) | Add strokes to the current selection |
| `Shift + Drag Handle` (Select) | Lock uniform proportions (resize) or `15°` steps (rotate) |
| `Alt + Resize Drag` (Select) | Temporarily toggle **Fixed** vs. **Proportional** stroke width |
| `Delete` / `Backspace` (Select) | Delete selected strokes |
| `Esc` (Select) | Cancel current drag/lasso, or clear the selection |

### Stylus Barrel Buttons (Defaults)
| Stylus Control | Default Action | Notes |
| :--- | :--- | :--- |
| **Button 1** (`Right Click`) | **Eraser (hold)** | Works while hovering or mid-stroke; restores previous tool when released |
| **Button 2** (`Middle / Back / Forward`) | **Undo** | Triggers once per press; customizable in **Settings & Shortcuts...** |

---

## 7. Customizing Settings & Shortcuts

Right-click the **Pen 11 icon in the system tray** for quick toggles, or open **Settings & Shortcuts...**:

### System Tray Menu
- **Toggle Cursor Mode (`Ctrl+Shift+2`)**
- **Toggle Ink Visibility (`Ctrl+Shift+1`)**
- **Clear Screen (`Ctrl+Shift+C`)**
- **Scale Stroke Width on Resize** — Off by default (keeps line thickness constant when resizing). Turn on to scale thickness proportionally with the object.
- **Tablet Profile Mode (Activate on Draw)** — Lets drawing activate Pen 11 so Gaomon/Wacom/Huion per-app profiles match `Pen 11.exe`.
- **Settings & Shortcuts...** — Opens the full customization window.
- **About** / **Exit (`Ctrl+Q`)**

### Inside "Settings & Shortcuts..."
- **Keep `Ctrl+1/2/3` & `Ctrl+Q` global in Cursor Mode (off = Safe Mode):**  
  Turn this **off** if you want browsers, VS Code, or Excel to keep `Ctrl+1`, `Ctrl+2`, `Ctrl+3`, and `Ctrl+Q` all to themselves whenever you're in Cursor Mode. You can still wake Pen 11 anytime with `Ctrl+Shift+2`, `Ctrl+Shift+1`, or `Ctrl+Alt+S`.
- **Pause scoped hotkeys for (excluded apps):**  
  Enter executable names separated by commas—for example:  
  `excel.exe, code.exe, photoshop.exe`  
  When one of those apps is active in the foreground, Pen 11 automatically pauses its drawing-scoped shortcuts (`Ctrl+Z`, `Ctrl+P`, `Ctrl+B`, etc.) so they never clash. *(Supports up to 64 `.exe` filenames.)*
- **Stylus Button 1 & Button 2:**  
  Pick built-in actions (`Disabled (Pass Through)`, `Hold: Eraser (release restores)`, `Hold: Highlighter (release restores)`, `Hold: Select / Lasso (release restores)`, `Tap: Toggle Eraser / Previous`, `Tap: Undo`, `Tap: Redo`, `Tap: Toggle Color Palette`, or `Tap: Clear Screen`) directly inside Pen 11 without extra OS hotkeys. Changes reflect immediately in the **`i` Help window** under **Stylus**.
- **Remap any of the 15 shortcuts:**  
  Type a new combination (using `Ctrl`, `Alt`, `Shift`, or `Win` + a key such as `A–Z`, `0–9`, `F1–F24`, `[`, `]`, `=`, `-`, arrows, or `Space`, or **standalone `F13–F24`** with no modifier key for tablet express keys). Clear a field to **disable** that shortcut (`Off` in the Help panel).
  - Each row shows a live status badge: **`Global`**, **`Scoped`**, **`Disabled`**, or **`Conflict (err)`** if another program already owns that shortcut.
  - Pen 11 blocks invalid or duplicate combinations before applying so you can't accidentally break your own controls.
  - Click **Apply** to activate changes immediately (saved to disk right away), or **Reset Defaults** to restore original bindings.

---

## 8. Troubleshooting & FAQ

### A shortcut doesn't work (or shows `Conflict (1409)`)
Another Windows app (such as PowerToys, a screenshot tool, or GPU software) has already registered that shortcut.
- For brush sizing, use **`Shift + Mouse Wheel`**.
- To pick a different key permanently, open **Tray → Settings & Shortcuts...**, find the row marked **`Conflict`**, change the binding, and click **Apply**.

### Pen 11 won't draw over Task Manager, PowerShell (Admin), or another Admin app
Windows security (**UIPI**) blocks standard apps from drawing above programs running as **Administrator**. You'll see a one-time tray notice:
> *"Pen 11 — Admin Window Detected: The active app runs as Administrator. Windows UIPI blocks non-elevated overlays from drawing over it."*

This is a built-in Windows protection. Either switch back to a non-elevated window or close Pen 11 and run it as Administrator only when annotating an elevated window.

### Launching `Pen 11.exe` shows a message instead of opening
- **`"An elevated (Administrator) instance of Pen 11 is already running."`** — An Admin copy is already open. Switch to it via the tray icon or close it first.
- **`"Pen 11 appears to be running already but did not respond to wake up. Check Task Manager if needed."`** — End the stuck `Pen 11.exe` process in Task Manager and relaunch.
- **`"Pen 11 could not initialize its local instance pipe. Try closing conflicting instances or restarting."`** — Close any stale `Pen 11.exe` copies or restart Windows.

### Pen 11 seems to block shortcuts in Chrome, Excel, or VS Code
1. Press **`Ctrl+Shift+2`** to enter **Cursor Mode** when you aren't actively drawing.
2. In **Tray → Settings & Shortcuts...**, turn **off** *"Keep `Ctrl+1/2/3` & `Ctrl+Q` global in Cursor Mode"* (**Safe Mode**).
3. Add apps you never want interrupted (e.g., `excel.exe, code.exe`) to **"Pause scoped hotkeys for"**.

### Using high-DPI displays, small screens, or screen mirroring
Pen 11 anchors its drawing canvas to your **primary Windows display** so strokes align cleanly on single screens and during **screen mirroring** (projectors or duplicated displays), and automatically re-snaps if your primary resolution or Windows DPI scaling changes. On smaller viewports or high scaling settings (such as 150%–200%), the floating toolbar automatically switches between **Normal**, **Compact**, and **Ultra** density tiers so every control remains visible above the taskbar.

### Pen 11 disappeared — where did it go?
Check the Windows notification area (click the `^` overflow arrow beside the clock) for the **Pen 11 icon**, or press **`Ctrl+Shift+1`** to unhide the canvas and expand the toolbar. Launching `Pen 11.exe` again also wakes up the running instance.

### Where can I check logs if something goes wrong?
Pen 11 writes diagnostic events, hotkey conflicts, and unexpected errors to:
```text
%LOCALAPPDATA%\Pen11\pen11.log
```
Attach that file when reporting a bug.

---

## 9. Where Pen 11 Stores Files & How to Reset

Pen 11 can run portably or be installed per-user. The installer registers Pen 11 in Windows Installed apps; the app does not install a background service or add a Windows startup entry.

| Purpose | Path |
| :--- | :--- |
| **Saved settings & custom shortcuts** | `%APPDATA%\Pen11\settings.json` |
| **Diagnostic & error log** | `%LOCALAPPDATA%\Pen11\pen11.log` (rotates automatically at 256 KB, up to 2 backups) |

- **Reset all settings to defaults:** Quit Pen 11 (`Ctrl+Q`), delete `%APPDATA%\Pen11\settings.json`, and relaunch.
- **Uninstall an installed copy:** Quit Pen 11 (`Ctrl+Q`) and use **Windows Settings → Apps → Installed apps**. The app and shortcuts are removed; settings and logs are preserved. Optionally delete `%APPDATA%\Pen11\` and `%LOCALAPPDATA%\Pen11\` to remove them.
- **Uninstall a portable copy:** Quit Pen 11, delete `Pen 11.exe`, and optionally remove the settings and log folders above.

---

## 10. Keeping This Guide Up to Date

Following a living-documentation workflow:
- **Single source of truth:** All default shortcuts, sizes, and settings match `DEFAULT_HOTKEY_BINDINGS` in `storage.py` and `HOTKEY_SPECS` / `FloatingHelpWindow` in `main.py`.
- **Update checklist on release:** Whenever a shortcut, tray menu item, setting, or error message changes in code, update **both** this guide (`docs/USER_GUIDE.md`) and the in-app **`i` Help window** (`FloatingHelpWindow` in `main.py`), then bump the *"Last verified against source"* date at the top of this file.
