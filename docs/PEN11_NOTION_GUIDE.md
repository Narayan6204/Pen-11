# Pen 11 — Product, Architecture & Extension Guide

> **Purpose:** A Notion-ready reference for remembering what Pen 11 does, how the
> pieces work together, and where to make changes when adding a feature.
>
> **Last verified:** 2027-01-02 (`v2.4.0`)
>
> **Primary runtime:** Windows 10/11, Python 3.11+, PyQt6
>
> **Repository:** `Narayan6204/Pen-11`

---

## 1. What Pen 11 is

Pen 11 is a Windows screen-annotation application. It creates a transparent,
primary-display PyQt6 overlay above other applications so the user can draw,
highlight, erase, select, and transform vector ink without changing the active
application.

The project has two related surfaces:

1. **Desktop app** — the production annotation tool in `main.py`.
2. **Web portal** — a Material Design 3 landing page, GitHub release downloader,
   and shortcut reference in `web/` (static HTML/CSS/JS; not an interactive canvas).

The desktop app is intentionally Windows-specific. It uses Win32 APIs for global
hotkeys, click-through behavior, DPI awareness, tablet behavior, process priority/EcoQoS,
capture exclusion, `GWLP_HWNDPARENT` panel ownership, and the system tray.

### Mental model

```text
User input
  -> Win32 hotkey filter / Qt mouse / Qt tablet events
  -> ShortcutSignals or OverlayWindow state
  -> vector paths + undo history
  -> backing cache + live selection layer
  -> transparent overlay and floating tool windows
```

The most important rule for future work is:

> **`OverlayWindow` owns drawing state and input. `MainAppCoordinator` owns
> composition and cross-component wiring. `ToolbarWindow` and floating panels
> should communicate through signals rather than directly mutating canvas state.**

---

## 2. Feature inventory

### Drawing and annotation

- **Pen** — freehand vector strokes, with pressure-sensitive width when a tablet
  supplies pressure data.
- **Highlighter** — translucent inking intended for emphasis.
- **Eraser** — sweep eraser that removes intersected strokes (spatial-hash accelerated).
- **Cursor / Select** — `ToolMode.CURSOR` provides passive click-through; `ToolMode.SELECT`
  enables click-select, lasso-select, drag, rotate, resize, recolor, and delete.
- **6-Shape flyout menu** — line, arrow, rectangle, rounded rectangle, triangle,
  and circle via `ToolbarWindow.shape_menu` (`CustomHoverMenu`).
- **Shift & Alt modifiers** — `Shift` constrains 45-degree line/arrow snapping, 1:1
  aspect ratios, 90-degree triangles, and 15-degree rotation snaps; `Alt` while resizing
  toggles proportional stroke-width scaling (`scale_stroke_width`).
- **Background modes** — transparent overlay, whiteboard (`#FFFFFF`), and blackboard (`#222222`).
- **Undo/redo** — strokes, eraser gestures, clear operations (up to `10` snapshots),
  recolors, and selection transforms are recorded up to `MAX_UNDO_STEPS = 5000`.
- **Wheel resizing** — `Shift + Mouse Wheel` smoothly resizes Pen/Shape (`±1 px`),
  Highlighter (`±5 px`), and Eraser (`±10 px`).

### Floating user interface

- Draggable primary toolbar with 3-tier viewport density scaling (`normal` 80 px,
  `compact` 68 px, `ultra` 56 px) via `ToolbarWindow._apply_viewport_density()`.
- Compact collapsible pill mode (`Ctrl+Shift+1`) for presentations and screen sharing
  (no dedicated toolbar Undo button; Undo uses `Ctrl+Z`).
- Floating color palette (`FloatingColorPalette`) with 12 built-in swatches (`COLORS`).
- Docked 6-shape flyout menu (`CustomHoverMenu`) anchored to `btn_shape`.
- Non-activating Help overlay (`FloatingHelpWindow`) triggered from the `i` button,
  reflecting live custom bindings and hotkey conflict badges.
- Live Settings & Shortcut Manager dialog (`SettingsAndShortcutsDialog`) accessible
  from `AppSystemTray` (`Settings & Shortcuts...`).
- Fade-in/fade-out panels with reversible animations and non-focus-stealing tooltips
  (`FadeTooltip`).
- Smart popup placement (`_smart_position()`) that flips and clamps against
  `availableGeometry()` and the Windows Taskbar.
- Temporary size feedback badge (`SizeFeedback`) showing the active tool and pixel size.
- The toolbar position persists; the color palette docks beside the toolbar on reopen
  or stays detached for the current session when dragged `> 35 px` away.

### Windows integration and performance

- Native `RegisterHotKey` / `WM_HOTKEY` handling via `Win32HotKeyManager` (`_HotKeyMessageWindow`)
  with **15 user-remappable hotkeys**, 3 registration tiers (Always Global, Canvas Open,
  Scoped), **Safe Mode** (`global_tool_hotkeys=False`), per-app `.exe` exclusions (up to 64
  apps), `WM_WTSSESSION_CHANGE` / `TaskbarCreated` re-registration, and `WM_INPUTLANGCHANGE`
  dynamic VK resolution.
- Single primary-display overlay (`QApplication.primaryScreen()`) tracking
  `primaryScreenChanged` and `geometryChanged` for single-display & screen-mirroring setups.
- Native Windows Ink (`tabletEvent()`) with `WA_TabletTracking(True)` hover barrel-button
  handling (`Button 1`/`Button 2`, mouse fallback, deferred tip-down restore), stylus
  eraser-end flipping, and optional **Tablet Profile Mode (`tablet_foreground_mode`)**
  preserving activation across draw, Undo/Redo, and Select actions for `Pen 11.exe` profiles.
- Standalone `F13–F24` virtual-key support (`0x7C–0x87`) alongside modifier + `F1–F24`
  hotkeys in `storage.py` and `parse_hotkey_string()`.
- Sparse `256x256` HiDPI `TileCache` (`0 MB` idle allocation, `O(dirty tiles)` rebaking)
  plus `128x128` spatial hash (`GRID_CELL = 128`) with `O(1)` front-eviction at
  `MAX_STROKES = 50000` (`_spatial_evict_front`).
- HiDPI pixmap Selection drag cache (`_prepare_selection_drag_cache()`) for 1-blit/frame
  drags, plus Win32 `GWLP_HWNDPARENT` owner binding (`_set_win32_owner`) for zero-flicker
  panel layering above `OverlayWindow`.
- Hardware WDDM cursor rendering (`<=64x64` physical px cached via `OrderedDict` LRU).
- Dynamic `ABOVE_NORMAL_PRIORITY_CLASS` / `BELOW_NORMAL_PRIORITY_CLASS` and Windows 11
  EcoQoS toggling (`_set_idle_power_mode`).
- UIPI elevated-window detection (`_warn_if_foreground_elevated`) showing a one-time tray
  notice when an Administrator app holds focus.
- Screen-capture exclusion (`WDA_EXCLUDEFROMCAPTURE`) for floating panels where supported.
- Session-scoped Win32 named mutex (`Local\Pen11_SingleInstance_Mutex_v1`) and per-session
  `QLocalServer`/`QLocalSocket` (`Pen11_SingleInstance_v1_s{SESSION_ID}`) in `SingleInstanceGuard`.
- Rotating file log (`%LOCALAPPDATA%\Pen11\pen11.log`, 256 KB × 2 backups).

### Persistence and distribution

- User settings are stored at `%APPDATA%\Pen11\settings.json`.
- Settings are validated and written through a temporary file followed by an atomic
  replace.
- The app is packaged as a portable PyInstaller executable and an optional per-user
  Inno Setup installer (`installer\Pen11.iss`); the installer preserves user settings
  and logs on uninstall.
- `Pen 11.spec` defines the executable build.

---

## 3. User workflow reference

### Quick start

1. Launch `Pen 11.exe` or run `main.py`.
2. Use `Ctrl+1` for Pen, `Ctrl+2` for Highlighter, or `Ctrl+3` for Eraser.
3. Draw over the active application on your primary display.
4. Use `Ctrl+Shift+2` to toggle passive Cursor mode while keeping existing drawings
   visible (disabled while canvas is hidden). Press it again to restore the previous
   drawing tool.
5. Use `Ctrl+Shift+1` to hide ink and collapse the toolbar into a compact pill.
6. Use `Ctrl+Alt+S` to enter Selection / Lasso mode (`ToolMode.SELECT`).
7. Use `Ctrl+Shift+C` to clear the canvas (undoable with `Ctrl+Z`).

### Shortcut map

All 15 bindings in `HOTKEY_SPECS` / `DEFAULT_HOTKEY_BINDINGS` can be remapped or
disabled in `SettingsAndShortcutsDialog` (**Tray → Settings & Shortcuts...**):

| Default Shortcut | Action Key | Behavior | Tier / Scope |
|---|---|---|---|
| `Ctrl+1` | `pen` | Pen tool | `tool_toggle` (Global; Scoped in Safe Mode) |
| `Ctrl+2` | `highlighter` | Highlighter tool | `tool_toggle` (Global; Scoped in Safe Mode) |
| `Ctrl+3` | `eraser` | Eraser tool | `tool_toggle` (Global; Scoped in Safe Mode) |
| `Ctrl+Alt+S` | `select` | Selection / Lasso mode | Always global |
| `Ctrl+Shift+1` | `visibility_toggle` | Hide / Show canvas & collapse/expand toolbar | Always global |
| `Ctrl+Shift+2` | `cursor_toggle` | Toggle Cursor mode (disabled while hidden) | Canvas Open (`ink_visible`) |
| `Ctrl+Q` | `quit` | Quit Pen 11 | `tool_toggle` (Global; Scoped in Safe Mode) |
| `Ctrl+Z` | `undo` | Undo | Scoped (visible, not Cursor, not excluded app) |
| `Ctrl+Y` | `redo` | Redo | Scoped |
| `Ctrl+Shift+Z` | `redo_alt` | Redo (Alt) | Scoped |
| `Ctrl+Shift+C` | `clear` | Clear screen | Scoped |
| `Ctrl+]` | `size_up` | Brush size + *(hold to repeat)* | Scoped |
| `Ctrl+[` | `size_down` | Brush size - *(hold to repeat)* | Scoped |
| `Ctrl+P` | `palette` | Toggle color palette | Scoped |
| `Ctrl+B` | `background` | Cycle Transparent / Whiteboard / Blackboard | Scoped |
| `Shift + Mouse Wheel` | — | Smooth brush/shape/eraser resize | Active drawing mode (Qt `wheelEvent`) |
| `Delete` / `Backspace` | — | Delete selected objects | Selection mode |
| `Shift` + Drag / Handle | — | Constrain geometry or `15°` rotate snap | Drawing / Selection |
| `Alt` + Resize Handle | — | Toggle fixed vs. proportional stroke width | Selection mode |
| `Esc` | — | Cancel drag/lasso, or clear selection | Selection mode |

### Selection behavior

`Ctrl+Shift+2` toggles passive Cursor mode (click-through) without clearing or hiding
existing drawings. `Ctrl+Alt+S` (or the toolbar's `↖️` Select button) activates
`ToolMode.SELECT`, which enables click selection, lassoing, and transforms. Do not
treat Cursor and Select as interchangeable when adding shortcuts or changing click-through
behavior.

1. Enter Selection mode with `Ctrl+Alt+S` (or click `↖️`).
2. Click a stroke (or drag a lasso) to select it.
3. Hold `Shift` to add objects to the current selection.
4. Drag inside the oriented bounding box to move (uses `_selection_drag_cache` HiDPI blit).
5. Drag a corner or side handle to scale (hold `Alt` to toggle stroke-width scaling).
6. Drag the rotation handle to rotate (`Shift` snaps in `15°` increments).
7. Hold `Shift` while scaling for uniform scaling.
8. Use the delete handle, `Delete`, or `Backspace` to remove selected objects.
9. Select a color in `FloatingColorPalette` to recolor the selected objects.
10. Press `Esc` to cancel an in-progress gesture or clear selection, or `Ctrl+Z` to undo.

Selection is based on visible stroked geometry, not only a loose bounding box. This
means a lasso must contain the actual ink of an object before it is selected.

---

## 4. Desktop architecture

### File map

| File | Responsibility |
|---|---|
| `main.py` | Desktop entry point, Win32 setup, Qt widgets, canvas, `TileCache`, hotkeys, tray, settings UI, coordinator |
| `storage.py` | `SettingsManager`, `DEFAULT_HOTKEY_BINDINGS`, `DEFAULTS`, `_sanitize()` atomic JSON persistence |
| `process_manager.py` | `SingleInstanceGuard` session-scoped Win32 mutex & `QLocalServer`/`QLocalSocket` IPC guard |
| `Pen 11.spec` | PyInstaller packaging configuration |
| `requirements.txt` | Runtime/build dependencies (`PyQt6>=6.6,<7`, `PyInstaller>=6.0,<7`) |
| `LICENSE` | MIT License (2026 Narayan Dev) |
| `test_selection.py` | Selection, transform, undo, and `Shift + Mouse Wheel` regression tests |
| `test_crash.py` | Headless/desktop Qt smoke test for selection, handles, and paint lifecycle |
| `serve.js` | Zero-dependency local server for the static web portal |
| `web/` | Static Material Design 3 landing page, release fetcher, and shortcut reference |
*(Local maintainer environments also keep gitignored development harnesses under `scratch/`, such as `scratch/verify_suite.py`.)*

### Core classes in `main.py`

#### `ToolMode`

```text
PEN = 0
HIGHLIGHTER = 1
ERASER = 2
CURSOR = 3
SHAPE = 4
SELECT = 5
```

`CURSOR` is passive click-through mode; `SELECT` is the interactive vector selection,
lasso, and OBB transform mode. Check existing mode transitions before adding a new mode.

#### `ShapeType`

```text
Line
Arrow
Rectangle
Rounded Rectangle
Triangle
Circle
```

#### `BackgroundMode`

```text
TRANSPARENT = 0
WHITEBOARD = 1
BLACKBOARD = 2
```

#### `ShortcutSignals`

The signal bus is the safe boundary between hotkeys, toolbar controls, tray actions,
and the coordinator. Add a signal here when a new UI action needs to reach another
component. Avoid making a toolbar call a canvas method directly unless the existing
pattern already requires it.

#### `TileCache`

Sparse `256x256` HiDPI `QPixmap` tile backing store (`TILE_SIZE = 256`). Allocates zero
VRAM/RAM until strokes are baked, supports `O(dirty tiles)` incremental rebaking
(`rebake_rect`, `bake_from_live_buffer`), and rebuilds on DPR changes.

#### `OverlayWindow`

The primary-display overlay (`QApplication.primaryScreen()`). It owns:

- `paths`: up to `MAX_STROKES = 50000` vector drawing objects.
- `canvas_cache` (`TileCache`) and `128x128` spatial hash (`GRID_CELL = 128`).
- Current tool mode, active pen, colors, sizes, `scale_stroke_width`, `tablet_foreground_mode`,
  and background mode.
- Mouse, tablet (`tabletEvent`), and `Shift + Mouse Wheel` (`wheelEvent`) handling.
- Shape construction (`_build_shape_path`) and capsule/outline hit-testing (`_stroke_hit_test`).
- Selection indices, oriented bounding box state, and `_selection_drag_cache` HiDPI pixmap.
- Undo/redo history (`MAX_UNDO_STEPS = 5000`, `MAX_CLEAR_UNDOS = 10`).
- Click-through flags (`set_click_through`) and UIPI elevated-foreground check.

Important behavior is concentrated around:

- `mousePressEvent`, `mouseMoveEvent`, `mouseReleaseEvent`, `tabletEvent`, `wheelEvent`
- `_draw_stroke`, `_build_shape_path`, `_erase_between`
- `_stroke_hit_test`, `_path_fully_contained`
- `_query_spatial_rect`, `_query_spatial_point`, `_spatial_evict_front`
- `_recalculate_master_obb`, `_capture_selection_states`, `_record_selection_transform`,
  `_begin_selection_scale`, `_prepare_selection_drag_cache`
- `_update_cursor` (`<=64x64` WDDM cursor), `_warn_if_foreground_elevated`
- `_on_primary_screen_changed`, `_on_screens_changed`, `set_click_through`

#### `FloatingPanel`, `CustomHoverMenu`, `FloatingColorPalette`, `FloatingHelpWindow`

Reusable non-activating floating widgets sharing fade animation, dragging, taskbar-safe
placement (`_smart_position()`), and capture exclusion (`WDA_EXCLUDEFROMCAPTURE`):

- `CustomHoverMenu` powers `ToolbarWindow.shape_menu`.
- `FloatingColorPalette` exposes the 12 `COLORS` swatches (docked or detached `> 35 px`).
- `FloatingHelpWindow` renders the Warm Parchment `i` shortcuts overlay synced via
  `refresh_shortcuts(settings, hotkey_mgr)` and `prepare_for_screen()`.

#### `ToolbarWindow`

Owns the primary toolbar controls, 3-tier viewport density scaling
(`_apply_viewport_density`: `normal` / `compact` / `ultra`), collapse/expand animation,
`HoldButton` 400 ms size menus, `shape_menu` (`CustomHoverMenu`), `SizeFeedback`,
and toolbar movement signals. (Does not include an Undo button; Undo uses `Ctrl+Z`.)

#### `AppSystemTray`

Owns the tray icon and context menu (visibility, cursor mode, clear screen,
**Scale Stroke Width on Resize**, **Tablet Profile Mode (Activate on Draw)**,
**Settings & Shortcuts...**, About, Exit).

#### `Win32HotKeyManager`, `_HotKeyMessageWindow`, `SettingsAndShortcutsDialog`

- `Win32HotKeyManager` manages the 15 `HOTKEY_SPECS` shortcuts across 3 tiers
  (Always Global, Canvas Open, Scoped), Safe Mode (`global_tool_hotkeys=False`),
  300 ms foreground polling for `hotkey_excluded_apps` and keyboard layout (`HKL`)
  changes, `probe_conflict()`, and `WM_WTSSESSION_CHANGE` / `TaskbarCreated` recovery.
- `SettingsAndShortcutsDialog` provides live editing (`F1–F24`, including standalone
  `F13–F24`), Stylus Button 1 & Button 2 barrel action selectors, conflict probing,
  Safe Mode, Tablet Profile Mode, stroke-width scaling, and excluded `.exe` management.

#### `MainAppCoordinator`

The composition root. It creates `SettingsManager`, `AppSystemTray`, `OverlayWindow`,
`ToolbarWindow`, `FloatingColorPalette`, `FloatingHelpWindow`, `SettingsAndShortcutsDialog`,
and `Win32HotKeyManager`. It restores settings (`_apply_saved_settings`), binds Win32
`GWLP_HWNDPARENT` panel ownership (`_bind_floating_owners`), maintains `enforce_z_order()`,
scopes hotkeys, and flushes settings on `_quit_app()`.

---

## 5. Runtime lifecycle

### Startup

1. `main.py` rejects non-Windows platforms.
2. Windows rendering, DPI, process, tablet, and AppUserModelID setup runs before
   the Qt application is created.
3. `QApplication` starts.
4. `SingleInstanceGuard.try_acquire()` prevents a duplicate process. A duplicate
   sends `WAKEUP` to the existing process and exits.
5. `MainAppCoordinator` creates the settings manager and UI components.
6. Saved settings are applied.
7. Native global hotkeys are registered through `Win32HotKeyManager`.
8. The overlay, toolbar, tray icon, and floating panels become available.

### Drawing

1. A mouse or tablet press enters the active tool path.
2. Incremental live segments render into the live stroke buffer (`O(1)` per move, avoiding
   GC stop-the-world pauses).
3. Points and pressure values are collected.
4. Movement updates only the necessary visual region.
5. Release finalizes the stroke, shape, or eraser gesture.
6. The completed object is appended to `paths` (with `O(1)` `_spatial_evict_front` if
   at `MAX_STROKES = 50000`), baked into `TileCache`, and recorded in `undo_history`.

### Selection

1. Drag gestures rasterize selected strokes once into `_selection_drag_cache` (HiDPI
   pixmap) for 1-blit/frame translation; rotate/scale transform vectors live.
2. Static cached tiles exclude selected strokes during the gesture.
3. The selection OBB and handles redraw over the dirty region.
4. On release, one transform transaction is recorded and `TileCache.rebake_rect`
   updates affected tiles.

### Shutdown

The coordinator unregisters hotkeys (`Win32HotKeyManager.unregister_all()`), flushes
pending settings with `sync=True`, closes dialogs/panels, releases `SingleInstanceGuard`,
and quits `QApplication` (with `cleanup_app_exit` registered via `atexit`).

---

## 6. Persistence reference

`SettingsManager` (`storage.py`) stores these validated keys in
`%APPDATA%\Pen11\settings.json`:

| Key | Default | Valid range / values |
|---|---:|---|
| `pen_size` | `5` | Integer `1..30` |
| `highlighter_size` | `25` | Integer `5..80` |
| `eraser_size` | `40` | Integer `10..100` |
| `pen_color` | `#000000` | Six-digit hex color |
| `highlighter_color` | `#FFCC00` | Six-digit hex color |
| `current_shape` | `Line` | `Line`, `Arrow`, `Rectangle`, `Rounded Rectangle`, `Triangle`, `Circle` |
| `scale_stroke_width` | `false` | Boolean |
| `global_tool_hotkeys` | `true` | Boolean (`false` = Safe Mode) |
| `tablet_foreground_mode` | `false` | Boolean (`true` = Activate on Draw) |
| `stylus_button1_action` | `'hold_eraser'` | One of `VALID_STYLUS_BARREL_ACTIONS` (`none`, `hold_eraser`, `hold_highlighter`, `hold_select`, `toggle_eraser`, `undo`, `redo`, `palette`, `clear`) |
| `stylus_button2_action` | `'undo'` | One of `VALID_STYLUS_BARREL_ACTIONS` (`none`, `hold_eraser`, `hold_highlighter`, `hold_select`, `toggle_eraser`, `undo`, `redo`, `palette`, `clear`) |
| `hotkey_bindings` | `DEFAULT_HOTKEY_BINDINGS` | Dict of 15 action IDs → validated chord (incl. standalone `F13–F24`) or `""` |
| `hotkey_excluded_apps` | `[]` | List of up to 64 lowercase `.exe` filenames |
| `hotkey_schema` | `2` | Integer `>= 1` (v1→v2 migrates legacy `Ctrl+Shift+1`/`2`) |
| `toolbar_x`, `toolbar_y` | `null` | Integer coordinate (`-32768..32768`) or `null` |

Tool-size limits are enforced consistently by saved-settings validation, keyboard
size changes, quick-size menus, and the runtime setters:

- Pen: `1..30 px`
- Highlighter: `5..80 px`
- Eraser: `10..100 px`

The Pen menu presets are `2, 4, 8, 12, 20, 30 px`, while the Highlighter and
Eraser menus expose their own presets including their maximum values. Keyboard
increments can select intermediate integer values and can reach the Pen minimum
of `1 px`.

To add a persisted preference:

1. Add a validated default to `storage.py:DEFAULTS`.
2. Extend `_sanitize()` with a strict type/range/value check.
3. Read it in `MainAppCoordinator._apply_saved_settings()`.
4. Write it from the relevant change handler, preferably with `set_many()` when
   several values change together.
5. Add a fallback for old settings files that do not contain the new key.
6. Document it in this table.

Do not store transient drawing paths in this settings file unless a deliberate
save/load document feature is being designed. Settings persistence and document
serialization are different concerns.

---

## 7. Customization cookbook

### Add a new color

1. Add the hex value to `COLORS` in `main.py`.
2. Add its readable name to `COLOR_NAMES`.
3. Confirm the palette layout still fits its panel.
4. Decide whether it should become a persisted default or remain a session-only
   swatch.
5. Update the feature documentation and any palette tests.

### Add a new shape

1. Add a `ShapeType` constant and update `storage.py:VALID_SHAPES`.
2. Add its icon in `create_shape_icon()` and action to `ToolbarWindow.shape_menu` (`CustomHoverMenu`).
3. Extend `_build_shape_path()` with the geometry.
4. Add Shift-constrained behavior if the shape has an aspect-ratio invariant.
5. Update selection hit testing, bounds, and deletion behavior.
6. Add a regression test for normal and degenerate dimensions.

### Add a new shortcut

1. Add a `ShortcutSignals` signal if the action is cross-component.
2. Add the default chord to `storage.py:DEFAULT_HOTKEY_BINDINGS`.
3. Add a `(hid, action_key, display_name, tier_rule, allow_repeat, dynamic_char)` entry
   to `HOTKEY_SPECS` and map its callback in `Win32HotKeyManager.apply_config()`.
4. Connect the signal in `MainAppCoordinator`.
5. Update `FloatingHelpWindow.refresh_shortcuts()`, `docs/USER_GUIDE.md`, and `README.md`.

Avoid adding shortcuts as always-global (`tier_rule=True`) unless strictly required.
Scoped registration prevents Pen 11 from hijacking shortcuts in other apps.

### Add a toolbar or flyout control

1. Prefer an existing `HoldButton`, `ClickMenuButton`, `CustomHoverMenu`, or `FloatingPanel`.
2. Add the UI control in `ToolbarWindow` (remembering 3-tier `_apply_viewport_density()`)
   or the appropriate floating panel.
3. Emit a signal instead of reaching into `OverlayWindow` directly.
4. Connect the signal in `MainAppCoordinator` and include it in `_bind_floating_owners()`
   / `enforce_z_order()` if it is a top-level floating panel.
5. Add a tooltip using `_install_fade_tooltip()`.
6. Check keyboard focus (`WS_EX_NOACTIVATE`), screen-edge placement (`_smart_position()`),
   screen capture exclusion (`exclude_from_capture()`), and high-DPI behavior.

### Add a new selection transformation

1. Define the gesture's start state and its invariant.
2. Capture identity-based selection snapshots before mutation.
3. Temporarily exclude selected objects from `TileCache` (or rasterize via
   `_prepare_selection_drag_cache` for translations).
4. Transform vector geometry during pointer movement.
5. Preserve independent visual properties such as pen width unless `scale_stroke_width`
   or `Alt` is active.
6. Record one undo transaction on gesture completion.
7. Rebuild affected `TileCache` tiles and handle cancellation (`Esc`, focus loss, hiding).

### Customize the web portal

The `web/` directory is a static Material Design 3 website (not a browser drawing engine):

| File | Use |
|---|---|
| `web/index.html` | Page markup, feature showcase, shortcut table, and JSON-LD structured data |
| `web/css/` | M3 tokens (`00-tokens.css`), layout (`01-layout.css`), components (`02-components.css`), motion (`03-motion.css`), warm theme (`05-warm-theme.css`), bundle (`index.css`) |
| `web/js/app.js` | Page bootstrap, navigation, theme toggle UI, download modal, toast HUD |
| `web/js/theme.js` / `theme-init.js` | Dynamic Light/Dark theme engine and early flash-free initialization |
| `web/js/shortcuts.js` | Interactive shortcut table filtering/copying |
| `web/js/github-release.js` | Live GitHub Releases API fetcher for `Pen-11` downloads |

---

## 8. Testing and verification

### Consolidated & focused suites

Run from the project virtual environment:

```powershell
venv\Scripts\python.exe -m unittest test_selection.py
venv\Scripts\python.exe test_crash.py
# Local maintainer environments with gitignored scratch/ suites:
venv\Scripts\python.exe scratch\verify_suite.py
venv\Scripts\python.exe scratch\verify_suite.py --skip-exe
```

When present locally, `scratch\verify_suite.py` runs `py_compile`, `test_selection.py` (offscreen & win32),
`test_crash.py`, all `scratch/test_*.py` regression suites, executable freshness checks,
and `scratch/smoke_test_exe.py` inside an isolated temporary `%APPDATA%` / `%LOCALAPPDATA%`
directory.

`test_selection.py` covers visible-ink lasso containment, additive/transform selection
behavior, recolor undo, transform undo, resize anchoring, drawing lifecycle, and
`Shift + Mouse Wheel` sizing.

`test_crash.py` exercises real Qt paint processing plus rotate/delete handle paths.
It exits non-zero if a smoke-test step fails; run under a Windows desktop session or set
`QT_QPA_PLATFORM=offscreen` when headless.

### Before submitting a desktop change

- Run `venv\Scripts\python.exe -m unittest test_selection.py`, `venv\Scripts\python.exe test_crash.py`, and (when present locally) `venv\Scripts\python.exe scratch\verify_suite.py --skip-exe` (or full `verify_suite.py` after rebuilding `dist\Pen 11.exe`).
- Run `python -m py_compile main.py storage.py process_manager.py`.
- Run `git diff --check`.
- Manually verify on Windows when the change involves Win32 APIs, a real tablet,
  display resolution/DPI changes, screen mirroring, taskbar boundaries, or screen capture.
- Benchmark `TileCache` rebuilds and `50k`-stroke spatial queries before changing rendering
  internals.
- Rebuild the executable (`Pen 11.spec`) for packaging or release changes.

### Build

```powershell
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe -m PyInstaller "Pen 11.spec" --noconfirm
```

The generated executable is placed under `dist\`. Build outputs are generated
artifacts and should not be treated as source documentation.

### Local web preview

```powershell
node serve.js
```

The server is only for local preview; deployment configuration is separate from
the desktop executable.

---

## 9. Fragile areas and rules of thumb

- **Windows-only APIs:** keep platform guards around `ctypes.windll` calls.
- **Qt initialization order:** rendering environment variables must be set before
  the Qt application is initialized.
- **Overlay input:** click-through, active drawing, `tabletEvent`, and `Shift + Mouse Wheel`
  resizing interact. Test them together after changing event handling.
- **Live buffer & spatial invariants:** every early release, `clear_screen`, or visibility
  hide must reset `_live_segs` / `_live_buffer` and preserve `_spatial_base_offset`
  invariants.
- **Animations:** stop/reverse existing animations rather than creating competing
  timers or animations. Preserve the current opacity/position when reversing.
- **Selection cache:** selected objects must be excluded from `TileCache` while being
  transformed, and `_selection_drag_cache` must be cleared cleanly on cancel or completion.
- **Undo semantics:** prefer one user action per completed gesture, not one action
  per mouse-move event.
- **Pen width:** selection resizing keeps stroke widths fixed unless `scale_stroke_width`
  or `Alt` is held.
- **Hotkey conflicts:** a new global shortcut can break the application underneath.
  Prefer scoped registration (`False`) or `tool_toggle` (honors Safe Mode) unless
  always-global is essential.
- **Persistence safety:** sanitize user-controlled settings and keep atomic writes.
- **Single-display & taskbar coordinates:** `OverlayWindow` tracks `primaryScreen()`,
  and floating panels clamp to `_safe_screen_rect(..., available=True)` (never full
  screen geometry) and re-bind `GWLP_HWNDPARENT` via `_bind_floating_owners()`.
- **Documentation accuracy:** verify version numbers, shortcuts, symbols, and asset
  checksums against current code before updating docs.

---

## 10. Suggested feature-development checklist

### Before coding

- [ ] Decide whether this is desktop-only, web-only, or both.
- [ ] Locate the owning component and existing helper/pattern.
- [ ] Define the user-visible behavior and keyboard/focus implications.
- [ ] Define undo, persistence, and cleanup requirements.
- [ ] Identify Windows-only behavior and manual verification needs.

### While coding

- [ ] Route cross-component actions through `ShortcutSignals`.
- [ ] Preserve vector state and `TileCache` / spatial-hash invariants.
- [ ] Handle first run, missing settings, focus loss, hiding, and interruption.
- [ ] Keep changes small and avoid introducing a second implementation of an
      existing helper.

### Before merging

- [ ] Add or update focused tests.
- [ ] Update `README.md` and `docs/USER_GUIDE.md` if user-facing behavior changed.
- [ ] Update this guide and `FloatingHelpWindow` if architecture, shortcuts, or
      extension points changed.
- [ ] Run `test_selection.py`, `test_crash.py`, local `scratch\verify_suite.py` checks (if present), compilation, and whitespace checks.
- [ ] Perform Windows manual checks for native APIs and visual behavior.

---

## 11. Where to look first

| Question | Start here |
|---|---|
| “How does a stroke get created?” | `OverlayWindow.mousePressEvent`, `mouseMoveEvent`, `mouseReleaseEvent`, `tabletEvent` |
| “How are shapes built?” | `OverlayWindow._build_shape_path`, `ShapeType`, `ToolbarWindow.shape_menu` |
| “How does selection work?” | `OverlayWindow` selection methods, `_prepare_selection_drag_cache`, and `test_selection.py` |
| “How are hotkeys, Safe Mode, and exclusions handled?” | `HOTKEY_SPECS`, `Win32HotKeyManager`, and `SettingsAndShortcutsDialog` |
| “Where are preferences & shortcuts stored?” | `storage.py` (`DEFAULTS`, `SettingsManager`) and `MainAppCoordinator._apply_saved_settings` |
| “Why is a popup off-screen or behind the canvas?” | `FloatingPanel._smart_position`, `_clamp_to_screen`, and `_bind_floating_owners` |
| “How does rendering stay fast at scale?” | `TileCache`, `_query_spatial_rect`, `_spatial_evict_front` (`MAX_STROKES = 50000`) |
| “How is single-instance IPC implemented?” | `process_manager.py` (`SingleInstanceGuard`) |
| “How do I package a release?” | `Pen 11.spec`, `requirements.txt`, `.github/workflows/build.yml` |
| “Where is the website?” | `web/index.html`, `web/css/`, `web/js/` |

---

## 12. Future ideas that fit the current architecture

These ideas are intentionally not implemented yet, and fit cleanly into existing extension points:

- Save/load named annotation documents instead of only saving preferences.
- Export the canvas to PNG/SVG/PDF.
- Add user-customizable color swatches beyond the built-in 12 `COLORS`.
- Add a presentation timer or annotation session reset.
- Add shape fill/stroke configuration.
- Add a plugin-like command registry around `ShortcutSignals`.
- Add an automated Windows UI matrix for DPI, tablet, screen mirroring, and capture exclusion.

When implementing one of these, update the architecture, persistence, testing, and
user workflow sections together; a feature is not complete if only the toolbar
button exists.
