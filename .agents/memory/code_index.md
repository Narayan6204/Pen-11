# Code Index — Pen 11
> Last Updated: 2026-12-19

---

## main.py (~329 KB, 7,283 lines) — Core Application

**Purpose**: PyQt6 frameless transparent overlay app — single primary-monitor sparse `256×256` physical-pixel-snapped tile drawing engine, `128×128` spatial hash grid, non-activating floating UI, remappable Win32 hotkey/Z-order manager, settings dialog, live minimal `Shortcuts` help panel, coordinator.

### Top-5 Fixes New Symbols (2026-12-19)

| Symbol | Line | Purpose |
|--------|------|---------|
| `_setup_logging()` | L31 | Rotating file logger (`%LOCALAPPDATA%\Pen11\pen11.log`, 256 KB × 2) |
| `_sync_native_hwnd_props()` | L425 | Applies `MicrosoftTabletPenServiceProperty` (`ensure_created=True` optional) |
| `_get_hwnd_exe_name()` | L447 | Lowercase executable basename lookup for per-app hotkey pause |
| `_is_process_elevated()` | L472 | Win32 `TokenElevation` check (`owns_proc` initialized before `try`) |
| `_is_hwnd_elevated()` | L505 | Detects elevated foreground apps for UIPI warning |
| `_eval_quad_segments()` | L2752 | Unified adaptive Bézier evaluator (`2–48` steps by polygon length + flatness) |
| `TileCache.bake_from_live_buffer()` | L1534 | O(dirty tiles) single-pass blit from `_live_buffer` into `256×256` tiles |
| `OverlayWindow._ensure_live_buffer()` / `_clear_live_buffer()` / `_release_live_buffer()` / `_paint_live_quad()` | L3313–L3359 | Incremental live stroke HiDPI rasterizer & VRAM lifecycle |
| `_expand_obb_to_handle_frame()` | L3202 | Ink half-width expansion + strict orthogonality + 28 px min handle box |
| `HOTKEY_SPECS` | L6259 | Canonical 17-action hotkey table (labels, defaults, tier, repeat flag) |
| `parse_hotkey_string()` | L6280 | Parses chord strings to `(mod_flags, vk, char, label)` via `VkKeyScanExW` |
| `_HotKeyMessageWindow` | L6340 | Unparented hidden top-level tool HWND receiving `WM_HOTKEY`, `WM_INPUTLANGCHANGE`, `WM_WTSSESSION_CHANGE`, `TaskbarCreated` |
| `Win32HotKeyManager` | L6391 | Remappable tiered Win32 hotkeys, conflict reporting (`1409`), 300 ms per-app pause, `unregister_all()` cleanup |
| `SettingsAndShortcutsDialog` | L6674 | Warm Parchment settings & shortcut remapping dialog (`global_tool_hotkeys`, `tablet_foreground_mode`, `scale_stroke_width`, `hotkey_excluded_apps`) |

### storage.py (222 lines) & process_manager.py
- `storage.py`: `DEFAULT_HOTKEY_BINDINGS` (`L29`), `SettingsManager` (`L67`, deep-copied `_last_flushed`/`get()`, `_last_write_error`, sanitized `scale_stroke_width`, `global_tool_hotkeys`, `tablet_foreground_mode`, `hotkey_bindings`, `hotkey_excluded_apps`).
- `process_manager.py`: Session-scoped `PIPE_NAME`, `last_error` (`already_running`, `access_denied`, `pipe_timeout`, `listen_failed`), `1.5s` mutex-to-pipe retry loop.

### Win32 Helpers & Hotkeys

| Symbol | Line | Purpose |
|--------|------|---------|
| `_set_idle_power_mode()` | L54 | Switches Win11 EcoQoS + process priority between active drawing and Cursor/Hidden idle |
| `_valid_hwnd()` | L242 | Returns valid native `HWND` (`IsWindow`) or `None` in offscreen/uncreated state |
| `_apply_win32_exstyle()` | L251 | Diff-gated `GWL_EXSTYLE` update + `SetWindowPos(SWP_NOACTIVATE \| SWP_FRAMECHANGED)` |
| `_set_topmost_noactivate()` | L272 | Re-asserts `HWND_TOPMOST` without activating (`SWP_NOACTIVATE`) |
| `_handle_noactivate_native_event()` | L280 | Returns `(True, MA_NOACTIVATE)` on `WM_MOUSEACTIVATE` |
| `exclude_from_capture()` | L288 | Cached `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` per `(hwnd, enabled)` |
| `_ButtonOpacityState` | L303 | Lightweight cursor-mode button state shim replacing `QGraphicsOpacityEffect` |
| `_safe_screen_rect()` | L317 | Null-safe `QApplication.primaryScreen()`/`screenAt()` wrapper (`1920x1080` fallback) |
| `_install_crash_hook()` | L329 | Bounded (`256 KB` rotated) crash traceback logger to `%LOCALAPPDATA%\Pen11\pen11_crash.log` |
| `_HotKeyMessageWindow` | L5265 | Dedicated hidden `QWidget` `HWND` for `RegisterHotKey`, `WM_INPUTLANGCHANGE`, and `WinIdChange` |
| `Win32HotKeyManager` | L5287 | Two-tier Win32 hotkeys (Global `Ctrl+1/2/3/Q/Shift+1/Shift+2/Alt+S`, Drawing-Scoped `Ctrl+Z/Y/C/P/B/]/[ /Alt+=/-`), repeat flag & conflict alerts |
| `setup_global_shortcuts()` | L5466 | Registers Tier 1 Global and Tier 2 Drawing-Scoped hotkeys without global message-filter hook overhead |

### Key Additions in OverlayWindow & MainAppCoordinator

| Method | Approx Line | Purpose |
|--------|-------------|---------|
| `OverlayWindow._restore_foreground_and_noactivate()` | L1221 | Re-applies `WS_EX_NOACTIVATE` and returns OS focus to `_prev_foreground_hwnd` after `SELECT` |
| `OverlayWindow.wheelEvent()` | L1649 | Forwards `Ctrl`/`Alt` (+ `Shift`) scroll; resizes `PEN`/`HIGHLIGHTER`/`ERASER`/`SHAPE` on `Shift + Wheel` |
| `FloatingHelpWindow` | L3249 | Non-activating scrollable Warm Parchment instructions & shortcuts overlay with `✕` close button |
| `_safe_screen_rect()` | L4017 | Null-safe `QApplication.primaryScreen()`/`screenAt()` wrapper (`1920x1080` fallback) |
| `_install_crash_hook()` | L4029 | Writes unhandled tracebacks in `console=False` builds to `%LOCALAPPDATA%\Pen11\pen11_crash.log` |
| `resource_path()` | L4050 | Resolves `_MEIPASS` / frozen executable directory / dev source path |
| `MainAppCoordinator.toggle_help()` | L4470 | Anchors, dismisses competing flyouts, clamps to screen, and fades in/out `FloatingHelpWindow` |
| `MainAppCoordinator.enforce_z_order()` | L4494 | Stacks `OverlayWindow` topmost then floating panels/help/popups/`SizeFeedback` above it |

### Classes

| Class | Line | Purpose |
|-------|------|---------|
| `ToolMode` | L351 | Enum: PEN, HIGHLIGHTER, ERASER, CURSOR, SHAPE, SELECT |
| `ShapeType` | L359 | Enum: LINE, ARROW, RECTANGLE, ROUNDED_RECTANGLE, TRIANGLE, CIRCLE |
| `BackgroundMode` | L367 | Enum: TRANSPARENT, WHITEBOARD, BLACKBOARD |
| `ShortcutSignals` | L386 | Central QObject signal bus for all UI + hotkey events |
| `_FadeTooltipEventFilter` | L418 | Single shared event filter attaching `FadeTooltip` without per-button closures |
| `FadeTooltip` | L444 | Non-activating fade tooltip (`windowOpacity`, capture-excluded, `shutdown()`) |
| `SizeFeedback` | L590 | Non-interactive temporary tool-size badge (`SWP_NOACTIVATE`) |
| `HoldButton` | L654 | QPushButton + 400ms long-press signal for size menus |
| `FloatingPanel` | L737 | Base frameless translucent window with shared drag clamp, palette snap, and `0.5px` cached border path |
| `CustomHoverMenu` | L985 | Grid popup panel anchored to toolbar buttons |
| `ClickMenuButton` | L1048 | Toggle QPushButton + anchor popup menus |
| `DragHandle` | L1087 | Drag grip delegating to shared clamping/snap helpers |
| `TileCache` | L1170 | Sparse `256×256` HiDPI `QPixmap` tile cache (`rebake_rect`, fractional-DPR `blit`, empty eviction) |
| `OverlayWindow` | L1333 | Main transparent fullscreen QMainWindow with `128×128` spatial grid, `O(1)` live strokes, and compact delta undo |
| `FloatingColorPalette` | L4192 | 12-swatch unparented color picker with `QRadialGradient` halo |
| `FloatingHelpWindow` | L4384 | Non-activating scrollable Warm Parchment instructions & shortcuts overlay with `✕` close button |
| `ToolbarWindow` | L4579 | Primary unparented floating toolbar with `[cursorMuted]` QSS dimming & pill collapse/expand animation |
| `AppSystemTray` | L5187 | System tray icon + persistent context menu (`self._menu`) + topmost About |
| `MainAppCoordinator` | L5505 | Master coordinator: wires unparented windows, applies settings before show, Z-order, durable teardown |

### Key Methods in OverlayWindow (L445)

| Method | Approx Line | Purpose |
|--------|-------------|---------|
| `set_click_through()` | L655 | Win32 SetWindowLongW -> WS_EX_TRANSPARENT toggle |
| `toggle_cursor_mode()` | L1246 | Reversible Cursor-mode toggle that preserves visible drawings |
| `_build_shape_path()` | L678 | Geometric paths with Shift-key snap (aspect ratio + 45deg) |
| `_draw_stroke()` | L744 | Render vector stroke with pen/highlighter settings |
| `_recalculate_master_obb()` | L757 | Oriented bounding box for selected paths |
| `_get_selection_handles()` | L776 | Rotation/delete handle positions; resizing uses OBB corners and sides |
| `_erase_between()` | L1113 | Sweep eraser, remove intersected strokes |
| `_detect_shape()` | L1155 | Auto-convert rough strokes to clean circles/lines |
| `_path_fully_contained()` | L1343 | Deterministic visible-ink containment test for lasso selection |
| `_capture_selection_states()` | L1370 | Snapshot selection geometry, points, width, and color for undo |
| `_record_selection_transform()` | L1393 | Record one completed move/rotate/scale gesture as undo |
| `_begin_selection_scale()` | L1420 | Start corner or side resize with opposite anchor |

### Key Methods in ToolbarWindow (L1402)

| Method | Approx Line | Purpose |
|--------|-------------|---------|
| `start_collapse()` | L1670 | Animate toolbar -> compact pill (cubic bezier) |
| `start_expand()` | L1702 | Animate pill -> full toolbar (cubic bezier) |

## test_selection.py — Selection Regression Tests

**Purpose**: Focused offscreen tests for visible-ink lasso containment, recolor undo, one-gesture transform undo, and resize-handle anchoring.

| Test | Purpose |
|------|---------|
| `SelectionGeometryTests` | Verifies selection geometry and resize initialization |
| `SelectionUndoTests` | Verifies recolor and transform undo restoration |

### Key Functions in MainAppCoordinator (L1864)

| Method | Approx Line | Purpose |
|--------|-------------|---------|
| `_apply_saved_settings()` | L1925 | Restore tool sizes, colors, shapes, toolbar position from storage |
| `_dock_color_palette()` | L3703 | Reset temporary palette drag state and place it beside the toolbar |
| `_show_size_feedback()` | L3104 | Show the current tool size beside its toolbar button |

### Top-Level Functions

| Function | Approx Line | Purpose |
|----------|-------------|---------|
| `create_shape_icon()` | L143 | Render antialiased shape -> QPixmap/QIcon dynamically |
| `setup_global_shortcuts()` | L1835 | Register native Win32 hotkeys, including Cursor and visibility toggles |

---

## storage.py (2 KB) — Settings Persistence

**Purpose**: JSON read/write for user preferences. Zero external dependencies (stdlib only).
**Storage path**: `%APPDATA%/Pen11/settings.json`

| Symbol | Line | Purpose |
|--------|------|---------|
| `SettingsManager` | L22 | Main settings manager class |
| `SettingsManager.get()` | L51 | Read a config key with default fallback |
| `SettingsManager.set()` | L55 | Write a single config key + flush to disk |
| `SettingsManager.set_many()` | L63 | Write multiple keys in one flush |

---

## process_manager.py (~3 KB) — Single Instance Guard

**Purpose**: Prevents duplicate instances using Win32 named mutex (`Local\Pen11_SingleInstance_Mutex_v1`) + `QLocalServer`/`QLocalSocket` (`Pen11_SingleInstance_v1`) IPC.

| Symbol | Line | Purpose |
|--------|------|---------|
| `SingleInstanceGuard` | L17 | Main guard class |
| `SingleInstanceGuard.try_acquire()` | L32 | Acquire Win32 mutex + pipe server or send `WAKEUP` to running instance |
| `SingleInstanceGuard.release()` | L72 | Close IPC server and release Win32 mutex handle |
| `SingleInstanceGuard._on_new_connection()` | L81 | Drain incoming `WAKEUP` connections via `conn.close()` |

---

## serve.js (1.5 KB) — Local Dev Server

**Purpose**: Zero-dependency Node.js HTTP server for local `web/` preview.
No classes — single script, run with `node serve.js`.

---

## test_crash.py (2 KB) — Headless Unit Tests

**Purpose**: Reproduces and validates vector selection, handle interactions, rotation, deletion.
Run headlessly (no display required for test assertions).

---

## web/index.html — Landing Page

**Purpose**: M3 landing page and product documentation with zero inline styles/scripts, native `<dialog>`, skip link, landmark separation, Schema.org `@graph` (`WebSite`, `BreadcrumbList`, `SoftwareApplication`, `HowTo`, `FAQPage`), PWA manifest link, and subsetted Material Symbols.

---

## web/js/theme-init.js — Pre-Paint Theme Boot

**Purpose**: Synchronously resolves `pen11_theme_mode` and sets `data-theme` / `data-theme-resolved` before first paint without violating strict `script-src 'self'` CSP.

---

## web/js/app.js — Web Bootstrapper

| Symbol | Line | Purpose |
|--------|------|---------|
| `App` | L11 | Orchestrator: theme controls, rAF scroll spy, hotkey table init, release tracker, native `<dialog>` focus trap/restore, safe DOM snackbar |

---

## web/js/theme.js — Color Engine

| Symbol | Line | Purpose |
|--------|------|---------|
| `ThemeEngine` | L10 | Manages `light`/`dark`/`system` theme state, `localStorage`, OS media listener, and Warm Parchment/Walnut meta `theme-color` |

---

## web/js/shortcuts.js — Shortcut Reference Matrix

| Symbol | Line | Purpose |
|--------|------|---------|
| `SHORTCUTS_DATA` | L6 | 19 verified desktop shortcut entries (15 remappable `HOTKEY_SPECS` + `Shift+Wheel`, `Shift+Drag`, `Alt+Resize`, `Esc`) |
| `ShortcutsManager` | L126 | Safe DOM search (including multi-chord `+` matching) and `aria-selected` category filter matrix |

---

## Crash-Hardening & Performance Additions (2026-12-19)

| File | Symbol | Purpose |
|------|--------|---------|
| `storage.py` | `_is_valid_hotkey_chord` | Reject malformed hotkey strings (`+++`, unknown keys) during sanitization |
| `main.py` | `_is_finite_pt`, `_is_finite_rect` | Guard pointer, tile cache, spatial hash, and painter against NaN/Inf |
| `main.py` | `_set_win32_owner`, `_set_topmost_noactivate` | Win32 `GWLP_HWNDPARENT` panel ownership + chained top-down `SetWindowPos` |
| `main.py` | `_HotKeyMessageWindow._rebind_wts` | Re-register `WTSRegisterSessionNotification` cleanly on `WinIdChange` |
| `main.py` | `OverlayWindow._prepare_selection_drag_cache`, `_apply_selection_drag_delta` | HiDPI pixmap drag caching with deferred single vector commit |
| `main.py` | `OverlayWindow._spatial_evict_front` | Offset-based O(1) spatial index update on `MAX_STROKES` front eviction |
| `main.py` | `OverlayWindow._ensure_backing_store_current`, `_finish_tablet_active_interaction` | Sync backing store on mid-stroke resize/DPR change and commit stylus on exit |
| `main.py` | `ToolbarWindow._apply_viewport_density` | Responsive compact/ultra toolbar sizing on low-height/high-DPI screens |
| `main.py` | `MainAppCoordinator._bind_floating_owners`, `cleanup_app_exit` | Floating panel owner binding and exception-safe interpreter teardown |
