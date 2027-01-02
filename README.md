# Pen 11

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows%2011%20%7C%2010-lightgrey.svg)
![Python](https://img.shields.io/badge/python-3.11+-yellow.svg)
![PyQt6](https://img.shields.io/badge/GUI-PyQt6%20Win32-green.svg)
[![Release](https://img.shields.io/badge/release-v2.4.0-blue.svg)](https://github.com/Narayan6204/Pen-11/releases/latest)
[![Website](https://img.shields.io/badge/Website-pen--11.pages.dev-orange?style=flat&logo=cloudflarepages)](https://pen-11.pages.dev/)

A lightweight, free screen annotation tool for Windows 10 and 11 (**v2.4.0**, `2027-01-02`). Annotate, sketch, and highlight over applications, presentations, IDEs, and video calls without taking focus away from the underlying window.

🌐 **Official Website & Docs:** Visit [pen-11.pages.dev](https://pen-11.pages.dev/) for releases, feature highlights, and documentation.

📘 **User Guide:** Read the plain-English [Pen 11 User Guide](docs/USER_GUIDE.md) for quick start, drawing tips, tablet setup (Gaomon/Wacom/Huion), custom shortcuts, and troubleshooting.

🧭 **Developer reference:** See the [Pen 11 Product, Architecture & Extension Guide](docs/PEN11_NOTION_GUIDE.md) for architecture, runtime flow, customization points, persistence, testing, and extension checklists.

<p align="center">
  <img src="assets/screenshot_palette.png" alt="Pen 11 Toolbar & Color Palette" height="400" style="margin: 0 28px;">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/screenshot_shapes.png" alt="Pen 11 Shapes Menu" height="400" style="margin: 0 28px;">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/screenshot_cursor.png" alt="Pen 11 Cursor Flyout" height="400" style="margin: 0 28px;">
</p>

---

## 📖 Story & Motivation

> *"While taking my NIELIT 'O Level' course, I found myself in need of a good screen annotation tool. However, I quickly realized that most existing options were either locked behind paywalls, bloated with unnecessary features, or suffered from laggy, outdated user interfaces.*
> 
> *Frustrated by these limitations, I decided to build my own solution using AI. The result is **Pen 11**—a blazing-fast, highly responsive, and meticulously optimized screen marker that respects your system's resources. It is entirely free and open-source, allowing anyone in the community to use it, learn from it, or modify it to suit their own needs."*

---

## 🥊 Pen 11 vs. Epic Pen vs. gInk

How does Pen 11 compare against traditional desktop screen markers?

| Feature | 🖊️ **Pen 11** | ✏️ **Epic Pen** | 🖋️ **gInk** |
| :--- | :--- | :--- | :--- |
| **Price & License** | **100% Free & Open Source (MIT)** | Free (Crippled) / **$25+ Pro Paywall** | Free & Open Source (GPL) |
| **UI & Design System** | **Warm Parchment Floating Pill UI** with animated collapse/expand & 3-tier DPI auto-scaling | Outdated legacy Win32 UI, rigid window frame | Barebones WinForms / GDI+ UI |
| **Pen Tablet & Stylus** | **Native pressure, auto eraser flip, custom barrel actions & Tablet Profile Mode** (`tabletEvent()`) | Stylus pressure & advanced features locked behind Pro | Basic Wintab/stylus support, no automatic eraser flip |
| **Rendering Engine** | **256×256 Sparse HiDPI `TileCache`** + `128×128` spatial hash (`O(1)` 50k stroke eviction) | $O(N)$ redraw loop; stutters under heavy drawing | GDI+ CPU redraw loop; noticeable lag on complex canvases |
| **Vector Selection & Lasso**| **Oriented Bounding Box (OBB)** with HiDPI pixmap drag cache & `GWLP_HWNDPARENT` zero-flicker layering | None in Free version; limited basic moves in Pro | None (bitmap-style clear/undo only) |
| **Geometric Shapes** | **6-Shape Flyout Menu** (Line, Arrow, Rectangle, Rounded Rect, Circle, Triangle) with `Shift`-constrain | Manual shapes locked behind paid Pro version | Rudimentary shapes, no gesture detection |
| **Display & Taskbar Safety** | **Primary-display snapped canvas & `_smart_position()`** with taskbar-safe auto-flip & screen-mirroring reliability | Basic dock snapping; frequently occluded by taskbar | Fixed positioning; can overflow display edges |
| **Hotkeys & Customization** | **15 remappable Win32 hotkeys (`F13–F24` supported)**, Safe Mode, per-app `.exe` exclusions, & live `i` Help overlay | Fixed hotkeys in Free version | Static INI hotkeys |
| **Installation** | **Portable `.exe` or optional per-user Windows installer** | Windows installer (`.msi`/`.exe`) required | Portable zip |
| **Web Companion** | **[Official Landing Page & Docs](https://pen-11.pages.dev/)** | None | None |

---

## ✨ Features & Engineering Highlights

### 🖊️ Pen Tablet & Stylus Support
* **Pressure-Sensitive Variable-Width Strokes:** Native `tabletEvent()` processing reads continuous hardware pressure (`event.pressure()`), tapering calligraphic strokes smoothly while preserving slow, delicate curves.
* **Automatic Stylus Eraser-End Flipping:** Detects stylus eraser flipping (`PointerType.Eraser`) to erase immediately and restore your previous drawing tool when flipped back.
* **Custom Stylus Barrel Buttons (`Button 1` & `Button 2`) + Hover Tracking:** Maps side barrel buttons (`Eraser (hold)` and `Undo` by default, or `Highlighter (hold)`, `Select (hold)`, `Toggle Eraser`, `Redo`, `Colors`, `Clear`, `Off`) in-process via `WA_TabletTracking` plus mouse Right/Middle/Back/Forward fallback, with deferred restore when released mid-stroke.
* **Easier Tablet Setup:** Pen 11 detects supported Gaomon, Wacom, and Huion drivers at launch and enables **Tablet Profile Mode** automatically unless you have explicitly turned it off. This helps the tablet driver recognize Pen 11 when using per-app profiles; standalone `F13–F24` express-key shortcuts are supported too.
* **Custom Stylus Buttons:** Choose what each stylus side button does, such as holding Eraser or triggering Undo, without setting up extra keyboard shortcuts.

### 🧭 Single-Display Snap, Screen Mirroring & Smart Popups (`_smart_position()`)
* **Primary-Display Hardware-Snapped Canvas:** `OverlayWindow` anchors directly to your primary display (`QApplication.primaryScreen()`) and adapts automatically to resolution, DPI, and `primaryScreenChanged` / `geometryChanged` events—ideal for single-screen workflows and projector/screen-mirroring sessions without cross-DPI distortion.
* **Taskbar-Safe Auto-Flip (`_smart_position()`):** Flyouts, the Color Palette, and the Help overlay compute `availableGeometry()` (`_safe_screen_rect()`) and flip orientation automatically with safety margins so panels never clip off-screen or hide behind the Windows Taskbar.
* **3-Tier Compact Toolbar Scaling:** `ToolbarWindow._apply_viewport_density()` automatically scales button sizes, padding, and collapsed pill height across **`normal`** (`80 px` wide), **`compact`** (`68 px`, viewport height `< 590 px`), and **`ultra`** (`56 px`, viewport height `< 470 px`) tiers for high-DPI and small displays.

### ⚡ Sparse `TileCache`, Spatial Hash & Non-Trailing Hardware Cursor
* **`256×256` Sparse HiDPI `TileCache`:** Allocates 0 MB when idle and incrementally bakes only dirty tiles (`O(dirty tiles)`) with integer-pixel blitting and `DevicePixelRatioChange` regeneration for sharp 4K/HiDPI ink.
* **`128×128` Spatial Hash & `O(1)` 50k Eviction:** Hit-testing, lasso selection, and sweep erasing query a `128×128` spatial hash (`GRID_CELL = 128`), with `O(1)` front-eviction via `_spatial_evict_front()` when exceeding `MAX_STROKES = 50,000`.
* **Hardware WDDM Cursor (`<=64×64` px):** Size-matched Pen, Highlighter, and Eraser cursors are rendered into HiDPI pixmaps capped at `64×64` physical pixels and cached via an `OrderedDict` LRU so the pointer stays crisp and never trails fast strokes.

### 📐 Zero-Flicker Vector Selection & HiDPI Drag Cache
* **Oriented Bounding Box (OBB) Engine:** Click-select or lasso strokes and transform them (move, scale, rotate with `15°` Shift-snap, recolor, or delete). Hold **`Alt` while resizing** to toggle proportional stroke-width scaling, or flip the default in Tray/Settings.
* **HiDPI Pixmap Drag Cache:** `_prepare_selection_drag_cache()` rasterizes selected strokes once at drag start so multi-stroke drags run at one blit per frame before committing vector transforms on release.
* **Zero-Flicker `GWLP_HWNDPARENT` Layering:** Floating panels bind Win32 ownership (`_set_win32_owner`) to `OverlayWindow` so controls stay strictly above the canvas without Qt hide coupling or Z-order flicker.

### 🎬 Compact Toolbar, `i` Help Overlay & Smooth Transitions
* **Compact Collapsible Pill:** Pressing `Ctrl+Shift+1` hides ink and animates the toolbar down to a compact pill handle. To keep the bar slim, the dedicated toolbar Undo button was removed while keeping `Ctrl+Z` (up to `5,000` undo steps + `10` clear snapshots) and `Ctrl+Y` / `Ctrl+Shift+Z` Redo.
* **`i` Help Overlay (`FloatingHelpWindow`):** Click the `i` button on the toolbar for a non-activating, Warm Parchment reference card that dynamically mirrors your custom bindings and flags any OS shortcut conflicts.
* **Zero Focus Stealing & Capture Exclusion:** Floating UI widgets use `Qt.WindowDoesNotAcceptFocus`, `WS_EX_NOACTIVATE`, and `WDA_EXCLUDEFROMCAPTURE` (where supported by Windows 10/11) so hovering or dragging never steals focus or clutters recordings.

### ⌨️ 15 Remappable Win32 Hotkeys, Safe Mode & App Exclusions
* **Native `RegisterHotKey` Engine (`Win32HotKeyManager`):** Uses `WM_HOTKEY` rather than global `WH_KEYBOARD_LL` hooks—zero polling lag and automatic re-registration on session unlock (`WM_WTSSESSION_CHANGE`), `TaskbarCreated`, and keyboard layout changes (`WM_INPUTLANGCHANGE`).
* **Customize in `Tray → Settings & Shortcuts...` (`SettingsAndShortcutsDialog`):**
  * Remap or disable any of the **15 shortcuts** with live OS conflict probing (`Conflict (err)` badges).
  * **Safe Mode:** Uncheck *"Keep `Ctrl+1/2/3` & `Ctrl+Q` global in Cursor Mode"* so browsers, Excel, and editors retain those shortcuts when you aren't drawing.
  * **Per-App Hotkey Exclusions:** Pause drawing-scoped shortcuts automatically whenever up to 64 configured `.exe` apps (e.g., `excel.exe, code.exe, photoshop.exe`) are in the foreground.

### 💾 Persistence, UIPI Admin Warning & Session-Scoped IPC
* **Atomic JSON Persistence (`SettingsManager`):** Saves preferences, sizes, colors, and shortcut bindings atomically to `%APPDATA%\Pen11\settings.json`.
* **Session-Scoped Win32 Mutex IPC (`SingleInstanceGuard`):** Uses `Local\Pen11_SingleInstance_Mutex_v1` plus a per-session `QLocalServer`/`QLocalSocket` (`Pen11_SingleInstance_v1_s{SESSION_ID}`) to wake the active instance cleanly and detect elevated-instance (`ERROR_ACCESS_DENIED`) conflicts.
* **UIPI Admin-Window Warning:** Detects when an elevated (Administrator) window holds focus and displays a one-time tray notice (`Pen 11 — Admin Window Detected`) explaining Windows UIPI overlay restrictions.

---

## 🎯 Target Use Cases

* **🎓 Educators & Teachers:**
  Annotate PowerPoint slides, digital textbooks, PDFs, and recorded lectures in real-time. Use the **Whiteboard/Blackboard mode** (`Ctrl+B`) for math formulas, code explanations, and cursive handwriting with full stylus pressure sensitivity.
* **💻 Developers & Designers:**
  Highlight lines of code during pull request reviews, sketch architecture and data-flow diagrams during live pair programming, and circle bugs directly over running applications without stealing window focus. Group, rotate, and scale strokes with pure vector Oriented Bounding Box (OBB) selection.
* **🎤 Business Presenters & Streamers:**
  Guide audience focus during webinars and software demos using highlighters, precision arrows, and callouts. Collapse the toolbar to an unobtrusive pill (`Ctrl+Shift+1`) when recording clean screencasts or sharing screens on Zoom, Teams, and OBS.

---

## ⚡ 3-Step Quick Start Guide

Get up and running in under 30 seconds:

1. **Download & Launch:** Choose the portable `Pen 11.exe` or install using the `Pen 11 Setup` installer. The installer is per-user, creates a Start Menu shortcut, and does not add Pen 11 to Windows startup. Neither option installs a background service.
2. **Start Drawing (`Ctrl+1`):** Use your mouse or graphics tablet to annotate anywhere on your primary display. Press `Ctrl+1` for Pen, `Ctrl+2` for Highlighter, or `Ctrl+3` for Eraser.
3. **Click Through (`Ctrl+Shift+2`) or Hide (`Ctrl+Shift+1`):** Press `Ctrl+Shift+2` to toggle Cursor Mode (clicks pass through while drawings stay visible), or `Ctrl+Shift+1` to hide ink and collapse the toolbar into a compact pill handle. Press `Ctrl+Shift+C` to clear the screen (undoable with `Ctrl+Z`).

Tool sizes are bounded for predictable rendering: Pen **1–30 px** (`±1 px`), Highlighter **5–80 px** (`±5 px`), and Eraser **10–100 px** (`±10 px`) via **`Shift + Mouse Wheel`** or hold-to-repeat `Ctrl+]` / `Ctrl+[`.

---

## 📦 Release v2.4.0 (2027-01-02)

See the [plain-language v2.4.0 release notes](docs/releases/v2.4.0.md) and download the portable app, ZIP, or optional Windows installer from the [GitHub release page](https://github.com/Narayan6204/Pen-11/releases/tag/v2.4.0).

The per-user installer does not require administrator permission or add Pen 11 to Windows startup. It creates a Start Menu shortcut, offers an optional desktop shortcut, and preserves your settings and logs if you uninstall it.

| Release download | Size | SHA-256 |
| :--- | :--- | :--- |
| `Pen.11.exe` / `Pen11-x64.exe` | `26,510,357` bytes (`25.3 MB`) | `989D7E3E9BE10F2A06C1F69F8BAD84D8773D68B844D45367AC961087B82A54F0` |
| `Pen-11-v2.4.0-Windows.zip` | `26,241,489` bytes (`25.0 MB`) | `723FB9737E971353AF468E8DF9A588404B9FEF23F9F60F0FEDB4E6485F41534F` |
| `Pen-11-Setup-2.4.0.0.exe` | `28,279,939` bytes (`27.0 MB`) | `1BCCB2193753FE138C2132994F92C1B50DD51662CF718BE09C20D7A1F0D4DB9A` |

---

## 📦 Release v2.3.0 (2026-12-19)

| Asset | Size | SHA-256 |
| :--- | :--- | :--- |
| `Pen 11.exe` / `Pen11-x64.exe` | `26,405,532` bytes (`25.2 MB`) | `F2A19A9A69C06C7C0E4EB628BBB8CFB1A35CEF22DA7F82A4883238FBC1182286` |
| `Pen-11-v2.3.0-Windows.zip` | `26,137,051` bytes (`24.9 MB`) | `B24191FA1348881CBFD615A32BE6F06CB6D1F24B482604EE5190F3DA2135EC9B` |

---

## ⌨️ Complete Shortcut Guide

All 15 keyboard shortcuts can be remapped (including standalone **`F13–F24`** keys for tablet express keys) or disabled in **Tray → Settings & Shortcuts...** and inspected anytime via the toolbar **`i` Help** button (`FloatingHelpWindow`):

| Default Shortcut | Action | Tier |
| :--- | :--- | :--- |
| `Ctrl` + `1` | Select **Pen Tool** (freehand vector inking) | Tool Toggle *(Global; Scoped in Safe Mode)* |
| `Ctrl` + `2` | Select **Highlighter Tool** | Tool Toggle *(Global; Scoped in Safe Mode)* |
| `Ctrl` + `3` | Select **Eraser Tool** | Tool Toggle *(Global; Scoped in Safe Mode)* |
| `Ctrl` + `Alt` + `S` | Select **Selection / Lasso Mode** | Always Global |
| `Ctrl` + `Shift` + `1` | **Hide / Show Canvas** (Collapses / Expands Toolbar) | Always Global |
| `Ctrl` + `Shift` + `2` | **Toggle Cursor Mode** (disabled while canvas is hidden) | Canvas Open |
| `Ctrl` + `Q` | **Quit Pen 11** | Tool Toggle *(Global; Scoped in Safe Mode)* |
| `Ctrl` + `Z` | **Undo** latest action (up to 5,000 entries, 10 clear snapshots) | Scoped |
| `Ctrl` + `Y` / `Ctrl` + `Shift` + `Z` | **Redo** undone action | Scoped |
| `Ctrl` + `Shift` + `C` | **Clear Screen** (undoable with `Ctrl+Z`) | Scoped |
| `Ctrl` + `]` / `Ctrl` + `[` | **Increase / Decrease** Active Tool Size *(hold to repeat)* | Scoped |
| `Ctrl` + `P` | Toggle **Color Palette** | Scoped |
| `Ctrl` + `B` | Cycle **Transparent → Whiteboard → Blackboard** | Scoped |
| `Shift` + `Mouse Wheel` | Smoothly resize **Pen / Shape (`±1px`), Highlighter (`±5px`), or Eraser (`±10px`)** | Active Drawing |
| `Delete` / `Backspace` | Delete selected strokes (in Selection Mode) | Selection Mode |
| `Alt` + `Resize Drag` | Toggle fixed vs. proportional stroke-width scaling | Selection Mode |
| `Esc` | Cancel drag/lasso, or clear current selection | Selection Mode |
| `Shift` + `Draw` / `Handle` | Constrain `1:1` square/circle, `90°` triangle, `45°` line/arrow, or `15°` rotate snap | Drawing / Selection |
| **Long-Press Tool (`400 ms`)** | Open quick-size preset menu (`Mini` – `Maximum`) | Toolbar |
| **Stylus Button 1** *(Right Click)* | **Hold: Eraser (release restores)** (default; customizable in **Settings & Shortcuts...**) | In-Process Stylus |
| **Stylus Button 2** *(Middle / Back / Forward)* | **Tap: Undo** (default; customizable in **Settings & Shortcuts...**) | In-Process Stylus |

> 💡 **Intelligent Hotkey Scoping:** Scoped shortcuts (`Ctrl+Z`, `Ctrl+Y`, `Ctrl+Shift+Z`, `Ctrl+Shift+C`, `Ctrl+P`, `Ctrl+B`, `Ctrl+]`, `Ctrl+[`) are automatically released when the canvas is hidden (`Ctrl+Shift+1`), in Cursor Mode (`Ctrl+Shift+2`), or whenever a foreground app matches your **excluded `.exe` list**. Enable **Safe Mode** in **Tray → Settings & Shortcuts...** to release `Ctrl+1/2/3` and `Ctrl+Q` in Cursor Mode too.

---

## ❓ Frequently Asked Questions (FAQ)

### 1. Which graphics tablets and styluses are supported?
Pen 11 supports Windows Ink / Wintab tablets and styluses including **Wacom**, **Huion**, **XP-Pen**, **Gaomon** (e.g., M1230), and **Microsoft Surface Pen** with pressure-sensitive stroke tapering, automatic eraser-end flipping, customizable **Button 1 & Button 2** barrel actions (`Eraser (hold)` / `Undo` by default), and standalone **`F13–F24`** express-key shortcuts. Enable **Tablet Profile Mode (Activate on Draw)** in the tray menu or **Settings & Shortcuts...** if your driver requires foreground focus to auto-switch to a `Pen 11.exe` button profile.

### 2. Does Pen 11 support multiple monitors, high-DPI scaling, or screen mirroring?
Pen 11 intentionally snaps its canvas to your **primary display** (`QApplication.primaryScreen()`) rather than spanning across multiple monitors. This prevents cross-DPI stretching, guarantees crisp alignment during **screen mirroring** (projectors and presentations), and adapts automatically when your primary screen resolution or scaling changes (`primaryScreenChanged` / `geometryChanged`). Popups use `_smart_position()` against `availableGeometry()` so they stay clear of the Windows Taskbar, and `ToolbarWindow._apply_viewport_density()` automatically scales between `normal`, `compact`, and `ultra` tiers on high-DPI or small screens.

### 3. How do I completely uninstall Pen 11?
For an installed copy, quit Pen 11 (`Ctrl+Q`) and uninstall **Pen 11** from **Windows Settings → Apps → Installed apps**. This removes the program and shortcuts but preserves your settings and logs so they are available if you reinstall. To remove those too, delete `%APPDATA%\Pen11\` and `%LOCALAPPDATA%\Pen11\`.

The portable copy has no installer entry: quit Pen 11 and delete `Pen 11.exe`. Pen 11 does not install a background service or start automatically with Windows.

### 4. Can I draw over fullscreen applications, games, and Administrator windows?
Pen 11 creates a transparent, click-through capable overlay using non-activating flags (`Qt.WindowDoesNotAcceptFocus` / `WS_EX_NOACTIVATE`) so it draws smoothly over slideshows, PDFs, browsers, IDEs, and games running in **Borderless Windowed** mode. Note that Windows **UIPI** prevents non-elevated overlays from drawing above elevated (**Administrator**) apps such as Task Manager or Admin PowerShell—Pen 11 detects this and shows a one-time tray notice (`Pen 11 — Admin Window Detected`).

### 5. How does Pen 11 manage drawing performance and undo history?
Completed strokes bake into a `256×256` sparse HiDPI `TileCache`, hit-testing and erasing use a `128×128` spatial hash with `O(1)` front-eviction at `50,000` strokes (`MAX_STROKES`), and selection moves use a single-blit-per-frame HiDPI pixmap drag cache. Undo history keeps up to `5,000` entries and `10` full-screen clear snapshots.

### 6. Does Pen 11 steal window focus from my active applications?
No. Both the overlay canvas and floating panels use non-activating Win32 flags by default, so typing, coding, and slide navigation continue uninterrupted unless you explicitly enable **Tablet Profile Mode (Activate on Draw)**.

---

## 💻 System Requirements

Pen 11 is a native PyQt6 desktop application with an event-driven idle loop and dynamic Windows 11 EcoQoS throttling when idle.

* **OS:** Windows 10 or Windows 11 (64-bit)
* **RAM:** Minimal idle footprint (`0 MB` tile allocation until ink is drawn; scales with canvas complexity and display DPR)
* **Graphics:** Any Windows-compatible graphics stack supported by Qt
* **Download size:** See the [latest GitHub release](https://github.com/Narayan6204/Pen-11/releases/latest) for current file sizes and SHA-256 checksums.
* **Display:** Supports standard, 2K, 4K, ultrawide, and high-DPI displays with automatic 3-tier toolbar density scaling

---

## 🛠️ Developer & Build Guide

### Installing & Running from Source
```bash
# 1. Clone the repository
git clone https://github.com/Narayan6204/Pen-11.git
cd "Pen-11"

# 2. Create the virtual environment (Python 3.11+ / 3.12 recommended)
py -3 -m venv venv

# 3. Install dependencies from requirements.txt (PyQt6 & PyInstaller)
venv\Scripts\python.exe -m pip install -r requirements.txt

# 4. Run the app
venv\Scripts\python.exe main.py
```

### Running Tests & Verification
```bash
venv\Scripts\python.exe -m unittest test_selection.py
venv\Scripts\python.exe test_crash.py
# In local dev environments that include scratch/:
# venv\Scripts\python.exe scratch\verify_suite.py --skip-exe
```

### Compiling Standalone Executable
```bash
venv\Scripts\python.exe -m PyInstaller "Pen 11.spec" --noconfirm --clean
```
*The compiled binary is written to `dist/Pen 11.exe`.*

### Building the Windows Installer
Install Inno Setup 6, build the standalone executable first, then compile `installer\Pen11.iss` from the repository root with the Inno Setup Compiler. The setup package is written to `dist\installer\` and installs per-user. It preserves `%APPDATA%\Pen11\` and `%LOCALAPPDATA%\Pen11\` when uninstalled.

---

## 🤝 Feedback, Bug Reports & Feature Requests

Found a bug, have a suggestion, or want to request a new feature? We'd love to hear from you!

* 🐛 **Found a bug?** Submit a [Bug Report](https://github.com/Narayan6204/Pen-11/issues/new?template=bug_report.md)
* 💡 **Have an idea?** Submit a [Feature Request](https://github.com/Narayan6204/Pen-11/issues/new?template=feature_request.md)
* 💬 **Browse discussions & open issues:** Visit [GitHub Issues](https://github.com/Narayan6204/Pen-11/issues)

---

## 💖 Support & Donate

If you find Pen 11 helpful for your studies, teaching, or daily workflow and want to support its continued development, you can buy me a coffee by scanning the UPI QR code below!

**UPI ID:** `narayanadev@ptyes`

<p align="center">
  <img src="assets/donate_qr.jpg" alt="UPI QR Code - narayanadev@ptyes" width="280">
</p>

---

## 📄 License & Credits

Released under the **[MIT License](LICENSE)** (Copyright © 2026 Narayan Dev).

Developed with ♥ by **Narayan Dev**.
