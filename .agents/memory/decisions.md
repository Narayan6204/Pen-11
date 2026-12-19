# Architecture Decisions — Pen 11
> Add new entries at the TOP. Newest first.

## Decision — 2026-12-19: `<= 64×64` Hardware Cursor Bounds, Incremental `_live_buffer` Rasterizer & Adaptive U-Turn Curve Subdivision

**Context**: Fast pointer motion showed visible Windows software pointer-trail ghosting (due to `148×148` / `222×222` dev-px cursor bitmaps exceeding the `64×64` WDDM hardware cursor plane), $O(N)$ live stroke redraw + per-tile `release` baking stalls, and polygonal/kinked tight turns caused by a `5`-step Bézier cap, `AA_CompressHighFrequencyEvents=True`, and micro-jitter `quadTo(P, P)` mutations.

**Choice**:
1. Constrain `_update_cursor()` bitmap dimensions cleanly to `<= 64×64` device pixels across DPR `1.0–3.0` while keeping real 1:1 brush geometry for standard Pen/Highlighter/Eraser sizes and zero glyph clipping.
2. Maintain an incremental HiDPI `_live_buffer` `QPixmap` during active `PEN`/`HIGHLIGHTER` strokes (drawing only the newest quadratic segment per `mouseMoveEvent`, compositing the single trailing tip with save/restore on translucent Highlighter, blitting finalized ink directly into `TileCache` via `bake_from_live_buffer()`, and releasing `_live_buffer` when idle/hidden).
3. Subdivide `_eval_quad_segments()` and `_eval_curve_polyline()` adaptively up to `48` steps by control-polygon arc length + flatness, disable `AA_CompressHighFrequencyEvents`, and prevent `< 4.0 px` micro-jitter from mutating `raw_pressures[-1]` after move 1.

**Rationale**: Keeps OS cursor movement on the zero-lag hardware cursor plane, drops per-move draw+paint to `< 0.14 ms` (`4–6 ms` release bake), preserves pixel parity with `_draw_stroke` (`0` diff on Pen; zero interior overlap on Highlighter), and produces smooth tight curves.

---

## Decision — 2026-12-19: Unparented Hidden Tool `_HotKeyMessageWindow`, Physical-Pixel `TileCache`, Ink-Expanded OBB & Unified Curve Tail

**Context**: Fixing Pen 11's Top 5 production defects exposed four subtle Win32/Qt6 geometry invariants: (1) `HWND_MESSAGE` message-only windows are skipped by `HWND_BROADCAST`, so `TaskbarCreated` re-registration is dead unless the hidden hotkey window is top-level; (2) non-dyadic fractional DPI (`1.1`/`1.33`) produces oblique highlighter alpha seams unless tiles snap to integer physical pixels and blit without `SmoothPixmapTransform`; (3) resize handles must wrap outer ink width (`half_w`) with orthogonal axes and a `28 px` minimum box while curve tails in `mouseReleaseEvent` must match `_eval_curve_polyline`, `_draw_stroke`, and live `paintEvent` so hit-testing never diverges from rendered ink; and (4) multi-monitor `_OverlayMonitorSurface` hides the controller `OverlayWindow`, requiring every repaint, cursor change, unhide, and `SELECT` focus call to route through scene helpers.

**Choice**:
1. Keep `_HotKeyMessageWindow` as a never-shown top-level tool HWND (`Tool | FramelessWindowHint | WindowDoesNotAcceptFocus`, `WA_ShowWithoutActivating`) so it receives `WM_HOTKEY`, `WM_INPUTLANGCHANGE`, `WM_WTSSESSION_CHANGE`, **and** `HWND_BROADCAST` `TaskbarCreated`.
2. Align `TileCache` tiles to `phys_px = max(1, int(round(TILE_SIZE * dpr)))` with `_tile_w_log = phys_px / dpr` and spawn `_OverlayMonitorSurface` windows when `len(screens) >= 2`, routing all 19 controller repaints via `_update_scene()`, cursor updates via `_set_scene_cursor()`, and `SELECT` focus to the surface under `QCursor.pos()`.
3. Expand selection OBBs via `_expand_obb_to_handle_frame(obb, half_w, min_dim=28.0)` (orthogonalizing sheared multi-select polygons) and close `mouseReleaseEvent` curves with `quadTo(last_point, end_pt)` + `raw_points.append(end_pt)` so live, committed, and hit-test geometry are identical.
4. Keep `WS_EX_NOACTIVATE` default while offering opt-in `tablet_foreground_mode`, per-app `hotkey_excluded_apps` pause, user-remappable `hotkey_bindings` (`SettingsAndShortcutsDialog`), and `scale_stroke_width` (`Fixed` default + `Alt` invert).

**Rationale**: Fixes all 5 critical reliability issues without hurting single-monitor memory/speed, guarantees `max_alpha_diff=0` across fractional DPRs (`1.1`, `1.33`, `1.5`), and passes full Win32/offscreen/clean-room `.exe` verification.

---

## Decision — 2026-12-15: Sparse `256×256` `TileCache`, `128×128` Spatial Hash Grid, Compact Transform-Delta Undo & Zero-`QGraphicsEffect` UI

**Context**: Profiling Pen 11 revealed four root causes of high RAM, frame drops, and input bugs: (1) full-screen monolithic `canvas_cache` + parented floating windows held virtual-desktop VRAM/DWM buffers even when idle or hidden; (2) eager per-stroke `QPainterPathStroker` `'hit_path'` objects consumed `+82.82 MB` per 5,000 strokes; (3) `mouseMoveEvent` recomputed all quadratic Bézier segments $O(N^2)$ from start to finish on every pointer sample with synchronous `gc.collect(0)` pauses; and (4) `QGraphicsOpacityEffect` / `QGraphicsDropShadowEffect` created offscreen FBO surfaces (`+61%` paint cost), while `Ctrl+Q` scoped registration broke quitting in Cursor/Hidden modes.

**Choice**:
1. Replace monolithic `canvas_cache` with sparse `256×256` HiDPI `TileCache` (lazy per-tile allocation, fractional-DPR seamless source-subrect `blit()`, empty-tile eviction) and unparent floating panels (`parent=None` in `MainAppCoordinator`) so `OverlayWindow.hide()` drops compositor/tile memory cleanly (`enforce_z_order()` + `QTimer.singleShot(0, ...)` preserve floating Z-order above `OverlayWindow` even during `SELECT` activation).
2. Replace eager `hit_path` geometry with a `128×128` Spatial Hash Grid (`@property paths` invalidation + `_compute_spatial_sig()`), cached `'bounds'`, quadratic Bézier curve midpoint polyline evaluation (`_eval_curve_polyline`), analytical capsule hit-testing, and `O(1)` incremental live stroke segment buffering (`_live_segs`) + single reused `QPen`.
3. Store invertible `QTransform` `'deltas'` on selection transforms (keeping `'states'` fallback & `'hit_path': None` reset compat) and cap `'clear'` undo history (`MAX_CLEAR_UNDOS = 10`).
4. Eliminate all `QGraphicsEffect` usage (`FadeTooltip` via `windowOpacity` + shared `_FadeTooltipEventFilter`; `FloatingColorPalette` via `QRadialGradient`; `ToolbarWindow` via `[cursorMuted="true"]` QSS + `_ButtonOpacityState` compat wrapper), animate `ToolbarWindow` `minimumHeight` on expand (`maximumHeight` on collapse), and promote `Ctrl+Q` (`hotkey_id=6`) to always-global (`register_global`).

**Rationale**: Cuts 5,000-stroke memory by 76% (`+82.82 MB` -> `+19.88 MB`), speeds up selection/erasing by 33×–64×, makes 1,000-point stylus drawing $O(1)$ per sample (`0.02 ms`), preserves 100% visual layout/animations and unit-test contracts, and ensures `Ctrl+Q` reliably exits from every mode.

---

## Decision — 2026-12-15: Win32 Mutex + `QLocalSocket.close()` Fix & Clean-Room `.exe` Packaging

**Context**: Auditing `Pen 11.spec` and frozen `dist\Pen 11.exe` execution exposed a broken dangling `qpdf.dll` Qt plugin (referencing excluded `qt6pdf.dll`), unguarded `primaryScreen()` calls, empty-`APPDATA` fallback to CWD, silent `console=False` exception loss, and a Windows `QLocalServer` race where `SingleInstanceGuard._on_new_connection()` crashed on `conn.disconnectFromClient()` (`AttributeError` caught by `_install_crash_hook()` during clean-room `.exe` smoke testing).

**Choice**:
1. Pair a Win32 named mutex (`Local\Pen11_SingleInstance_Mutex_v1`) with `QLocalServer` in `process_manager.py`, flush client `WAKEUP` writes, and close server sockets with `conn.close()` instead of non-existent `conn.disconnectFromClient()`.
2. Exclude `qpdf.dll` and unused global `.pth` packages in `Pen 11.spec`, guard `primaryScreen()` via `_safe_screen_rect()`, log unhandled tracebacks via `_install_crash_hook()`, and harden `APPDATA` resolution in `storage.py`.
3. Compile cleanly via `--noconfirm --clean` into `dist\Pen 11.exe` and verify via an isolated `scratch/smoke_test_exe.py` harness (checking Win32 windows, `WS_EX_NOACTIVATE`, duplicate-instance IPC survival, and zero crash logs).

**Rationale**: Ensures standalone `Pen 11.exe` builds deterministically without broken Qt plugin imports, silent startup crashes, or duplicate-launch crashes.

---

## Decision — 2026-12-13: Non-Activating Scrollable `FloatingHelpWindow` & Dynamic Toolbar `i` Button

**Context**: Adding an in-app `i` info button to `ToolbarWindow` that opens an instructions & shortcuts panel with a cross (`✕`) close button risked breaking Cursor Mode active-button checks, hard-coded `557` collapse/expand height assertions, focus-stealing via `QScrollArea`/`QPushButton`, toolbar overlap when anchored to centered `btn_info`, and sibling flyout collisions with `color_palette` / `shape_menu` / `cursor_menu`.

**Choice**:
1. Add `btn_info` (`24x24`, `NoFocus`, `_install_fade_tooltip`, excluded from `_set_active_tool`) to `ToolbarWindow` and replace hardcoded `557` collapse/expand height fallbacks with dynamic `sizeHint().height()`.
2. Subclass `FloatingPanel` as `FloatingHelpWindow` (`parent=self.overlay`, separate `HELP_WINDOW_STYLESHEET`) with fixed screen-clamped dimensions before `fade_in(160)` and matching `sizeHint()`, non-focusable `QScrollArea`/`btn_close` (`NoTextInteraction` labels), and Warm Parchment shortcut cards derived strictly from `main.py` behavior.
3. Anchor `toggle_help()` horizontally against `self.toolbar` (`FloatingPanel._smart_position(self.help_window, self.toolbar, prefer_left=True, gap=8)`) with mutual fade-out dismissal against docked `color_palette`, `ClickMenuButton` flyouts, and size preset `QMenu`s, plus explicit inclusion in `enforce_z_order()`, `hide_toolboxes()`, and `_quit_app()`.

**Rationale**: Reuses `FloatingPanel`'s proven non-activating Win32/drag/fade infrastructure (Ponytail) while preventing overlap, sibling collisions, focus stealing, and collapsed-pill bloat.

---

## Decision — 2026-12-13: Non-Activating UI with Selective SELECT-Only Focus, Global Ctrl+1/2/3 Wakeup, and Shift+Wheel Brush Resize

**Context**: Pen 11 previously stole OS foreground focus via `OverlayWindow.mousePressEvent` (`self.setFocus()`), lacked `WS_EX_NOACTIVATE` / `WindowDoesNotAcceptFocus` on `OverlayWindow`, `ToolbarWindow`, and `FloatingPanel`, left `Ctrl+Q` registered globally, un-synced toolbar/cursor/Z-order state when returning from Cursor or Hidden mode (`set_click_through()` omitted `SetWindowPos HWND_TOPMOST`), and blocked hold-to-resize (`MOD_NOREPEAT`) or silent-failed `Ctrl+]`/`Ctrl+[` (`ERROR_HOTKEY_ALREADY_REGISTERED` 1409) without a Shape resize path or wheel fallback.

**Choice**:
1. Keep `OverlayWindow` (outside `ToolMode.SELECT`), `ToolbarWindow`, `FloatingColorPalette`, `CustomHoverMenu`, `SizeFeedback`, and `FadeTooltip` strictly non-activating (`WS_EX_NOACTIVATE` + `WM_MOUSEACTIVATE -> MA_NOACTIVATE` + `NoFocus` buttons; avoid `super().nativeEvent()` due to PyQt6 6.11 virtual dispatch access violation and return `(False, 0)`). Activate `OverlayWindow` solely on left-click / pointer down in `ToolMode.SELECT` after recording `_prev_foreground_hwnd`, and immediately restore foreground focus + `WS_EX_NOACTIVATE` when leaving `SELECT`, pressing `Esc`/`Delete`/`Backspace`, empty-lasso release, hiding, `undo()`, or `redo()`.
2. Confirm user preference to keep `Ctrl+1`, `Ctrl+2`, and `Ctrl+3` always-global (alongside `Ctrl+Alt+S`, `Ctrl+Shift+1`, `Ctrl+Shift+2`) via a dedicated `_HotKeyMessageWindow` HWND, while moving `Ctrl+Q` to Drawing-Scoped (`register_scoped`) alongside `Ctrl+Z/Y/Shift+Z`, `Ctrl+Shift+C`, `Ctrl+P`, `Ctrl+B`, `Ctrl+]/[`, and backup `Ctrl+Alt+=/-`.
3. Add `Shift + Mouse Wheel` live brush resizing (vertical + horizontal wheel tilt, 120-tick accumulator, `Ctrl|Alt` scroll-forwarding priority) for `PEN`, `HIGHLIGHTER`, `ERASER`, and `SHAPE`, drop `MOD_NOREPEAT` on size chords, and enforce topmost Z-order hierarchy via `MainAppCoordinator.enforce_z_order()`.

**Alternatives Considered**:
- Registering bare `Delete`/`Backspace`/`Esc` globally via `RegisterHotKey` while `WS_EX_NOACTIVATE` is active (rejected because kernel `RegisterHotKey` would intercept `Esc`/`Backspace`/`Delete` inside Start Menu, Alt+Tab, and external apps whenever ink was selected).
- Moving `Ctrl+1/2/3` to drawing-scoped only (rejected per user preference for direct Cursor-to-Pen/Highlighter/Eraser wakeup).

**Rationale**: Separates non-activating drawing/floating UI from `SELECT`-mode keyboard editing without kernel-level key hijacking, prevents hotkey collisions in Cursor mode (`Ctrl+Q`), provides reliable layout- and collision-independent sizing via `Shift + Wheel` and `Ctrl+Alt+=/-`, and ensures deterministic Win32 Z-order recovery across displays.

## Decision — 2026-11-26: Enforce Zero-`'unsafe-inline'` CSP via Declarative CSS Tokens & Native Web APIs

**Context**: The companion website relied on an inline `<head>` theme script, 237 inline `style="..."` attributes across `web/index.html` and JS templates, a runtime `<style>` injector in unused `ripple.js`, dynamic `document.documentElement.style.setProperty` overrides in `theme.js`, a `502.9 KB` JPEG background with CSS `filter: invert()` on dark mode, and custom `<div>` modal overlays without native top-layer focus trapping.

**Choice**: Move light Warm Parchment and dark Warm Walnut tokens declaratively into `web/css/00-tokens.css` (removing 120+ JS runtime palette mutations and 215 `!important` overrides in `05-warm-theme.css`), extract pre-paint theme init to `web/js/theme-init.js`, convert `#download-preference-modal` to native `<dialog>`, bake a native `bg_warm_waves_dark.webp` (`28.1 KB`) alongside `bg_warm_waves.webp` (`34.2 KB`), subset Material Symbols Rounded to the exact 38 used glyphs (`36 KB`), and ship strict zero-`'unsafe-inline'` headers across `web/_headers`, `firebase.json`, and `serve.js`.

**Alternatives Considered**:
- Allowing `'unsafe-inline'` or per-commit SHA-256 CSP hashes on inline `<script>` / `style=` blocks
- Keeping CSS `filter: invert()` on dark mode waves and stacked full-section `backdrop-filter: blur()` layers

**Rationale**: External synchronous `theme-init.js` + CSS-only semantic utilities achieve `script-src 'self'` and `style-src 'self' https://fonts.googleapis.com` cleanly on static hosts (Cloudflare Pages, GitHub Pages, Firebase) without brittle hashes or server middleware, while dramatically cutting payload weight and GPU compositing cost.

## Decision — 2026-11-26: Isolate 2026 Web Engineering Standards Into Its Own Skill

**Context**: Integrating Netguru's 2026 Web Development Best Practices introduced stack governance (TypeScript `strict: true`, Next.js SSG/RSC boundaries), code quality (ESLint/Prettier, pragmatic DRY, 80% diff coverage), trunk-based Git, AI coding review guardrails, OWASP Top 10, and Vitest/Playwright/Docker CI parity alongside performance, accessibility, SEO, and deployment updates.

**Choice**: Keep design, motion, SEO/CWV/WCAG 2.2, and hosting/CSP headers inside the existing web skills while adding one focused sibling skill (`.agents/skills/web-engineering-standards/`) registered in `GEMINI.md` Section 3, scoped strictly to workspace `.agents/skills/`.

**Alternatives Considered**:
- Cramming Git workflow, Playwright/Vitest, OWASP, and Copilot PR review rules into `web-publishing-deployment` (hurts progressive disclosure discovery and blurs responsibilities)
- Also modifying global plugins in `~/.gemini/config/plugins/` without explicit instruction (blocked by workspace-only write rules)

**Rationale**: Progressive disclosure injects only skill `name` and `description` at startup. Giving software-engineering gates a dedicated skill prevents trigger misses and token bloat while leaving every topic with a single canonical owner and updating workspace skills that already take #1 priority over global duplicates.

## Decision — 2026-11-03: Use Ctrl+Alt+S for Selection Mode

**Context**: Selection Mode had no keyboard shortcut after removing the obsolete
`Ctrl+4` Cursor shortcut.

**Choice**: Register `Ctrl+Alt+S` globally for the existing Selection Mode signal.

**Rationale**: The mnemonic `S` makes the action discoverable while the modifier
combination avoids changing the established numbered drawing-tool shortcuts.

## Decision — 2026-11-03: Separate Cursor Toggle from Canvas Visibility

**Context**: The old `Ctrl+5` visibility shortcut was being repurposed, while
Cursor mode needed a reversible workflow that did not hide existing annotations.

**Choice**: Use `Ctrl+Shift+1` to enter click-through Cursor mode and restore the
previous drawing tool on the next press. Use `Ctrl+Shift+2` solely to toggle ink
visibility and toolbar collapse/expand. Do not register a separate `Ctrl+4`
shortcut.

**Rationale**: Users can pass input to the underlying application without losing
their annotations, and can independently hide/show the canvas when presenting.

## Decision — 2026-11-03: Use a Temporary Non-Interactive Size Badge

**Context**: One-pixel keyboard size changes are precise but otherwise invisible,
so users cannot tell which size is active.

**Choice**: Show a short-lived `Tool: N px` badge beside the active toolbar button
after keyboard and quick-menu size changes. Keep it non-interactive and clamp its
position to the active monitor.

**Alternatives Considered**:
- Change the button tooltip permanently
- Show a centered notification over the drawing canvas
- Animate a child widget inside the toolbar

**Rationale**: A local badge provides immediate context without covering the canvas
or stealing input. A plain top-level label avoids the known QGraphics opacity and
layout geometry animation crash paths.

## Decision — 2026-11-03: Optimize Pen Presets for Handwriting

**Context**: Most handwriting uses small Pen sizes, while users still need access
to intermediate sizes and the `1 px` minimum.

**Choice**: Use Pen quick-size presets `2, 4, 8, 12, 20, 30 px`; retain keyboard
increment/decrement across the full `1..30 px` range.

**Alternatives Considered**:
- Keep evenly spaced presets
- Add every integer to the menu
- Raise the minimum and remove one-pixel keyboard access

**Rationale**: The six presets prioritize common handwriting sizes without making
the menu noisy. Keyboard stepping preserves precise control when a preset is not
enough.

## Decision — 2026-11-03: Bound Drawing Tool Sizes

**Context**: Large eraser sizes caused visual disturbance, and keyboard increments
could exceed the quick-size menu's largest option.

**Choice**: Enforce Pen `1..30 px`, Highlighter `5..80 px`, and Eraser `10..100 px`
across settings validation, keyboard size changes, and quick-size menus.

**Alternatives Considered**:
- Keep the existing maximums (`50`, `100`, and `200`)
- Limit only the eraser
- Use different limits for saved settings and interactive controls

**Rationale**: One consistent policy prevents invalid saved values and avoids
confusing differences between the toolbar and keyboard controls. A `1 px` pen
supports fine annotation while the reduced maxima protect visual stability.

## Decision — 2026-11-03: Keep Color Palette Position Session-Only

**Context**: Persisting the color palette's detached coordinates made it reopen at
an old location instead of near the main toolbar.

**Choice**: Do not read or write palette coordinates. Allow dragging while open,
but reset the palette to the toolbar-adjacent dock position whenever it is opened
again or restored after canvas visibility changes.

**Alternatives Considered**:
- Continue persisting the last dragged coordinates
- Keep the last position in memory for the process lifetime
- Remove dragging from the palette

**Rationale**: The requested interaction keeps temporary freedom to drag without
creating a sticky layout state. Existing toolbar and shape-toolbox persistence is
unaffected.

## Decision — 2026-11-03: Maintain a Single Notion-Ready Extension Guide

**Context**: Feature behavior and customization knowledge was spread across the
README, implementation files, tests, and the web companion.

**Choice**: Keep a dedicated `docs/PEN11_NOTION_GUIDE.md` that explains the product,
runtime lifecycle, architecture boundaries, persistence, shortcuts, extension
recipes, testing, and fragile areas. Link to it from the README.

**Alternatives Considered**:
- Put all maintainer guidance in `README.md`
- Create separate feature, architecture, and customization documents
- Use an external Notion page as the only source of truth

**Rationale**: A single Markdown source is easy to version with code, can be pasted
or imported into Notion, avoids README overload, and keeps future feature work
grounded in the actual repository.

## Decision — 2026-10-18: Preserve Stroke Width During Selection Resize

**Context**: Repeatedly shrinking and enlarging a selected stroke caused its pen width to change and produce visually bold results.

**Choice**: Selection resize transforms the stroke path and pressure points but leaves the stored pen width unchanged.

**Alternatives Considered**:
- Scale pen width with the average geometric scale
- Recompute width from the current transformed bounding box

**Rationale**: Pen width is an intentional drawing property, not selection UI state. Keeping it stable prevents cumulative visual thickening and makes repeated resize operations predictable.

## Decision — 2026-10-18: Geometry-Based Selection Transactions

**Context**: Xournal++ selection behavior exposed gaps in Pen 11's lasso semantics, modifier behavior, resize handles, and undo history.

**Choice**: Select strokes based on sampled visible stroked geometry, capture identity-based pre-gesture snapshots, and commit one undo action when a move, rotation, scale, or recolor gesture completes. Add Shift modifiers for additive selection, rotation snapping, and uniform scaling.

**Alternatives Considered**:
- Continue using bounding-box coverage for lasso selection
- Record every pointer-move mutation as a separate undo entry
- Add translation grid snapping without an existing Pen 11 grid model

**Rationale**: Visible-ink containment matches the intended complete-element selection semantics, identity snapshots survive index shifts, gesture-level undo preserves a usable history, and unsupported grid behavior was intentionally not invented.

---

## Decision — 2026-08-21: Persistent Memory via Markdown Files

**Context**: AI agent was re-scanning the full codebase (93KB main.py) on every session, wasting time and context budget.

**Choice**: Use 4 markdown files in `.agents/memory/` as a persistent mind map.

**Alternatives Considered**:
- SQLite DB: Overkill, hard to read/edit manually
- Single large memory file: Gets unwieldy, harder to update incrementally
- JSON format: Less readable for the AI to parse quickly

**Rationale**: Markdown is human-readable, AI-readable, git-friendly, and editable.
4 focused files (mindmap, index, sessions, decisions) each serve a distinct purpose and stay lean.

---

## Decision — 2026-08-21: Windows-Only ctypes for Click-Through

**Context**: Need to make the overlay window transparent to mouse events so user can interact with apps beneath it.

**Choice**: `ctypes.windll.user32.SetWindowLongW` with `WS_EX_TRANSPARENT` flag.

**Alternatives Considered**:
- PyQt6 setAttribute(Qt.WA_TransparentForMouseEvents): Does not work reliably for fullscreen overlays on Windows
- Third-party win32 library: Adds dependency; ctypes is stdlib

**Rationale**: Direct Win32 API via ctypes is the most reliable approach for transparent overlays on Windows. App is Windows-only by design.

---

## Decision — 2026-08-21: QLocalServer for Single Instance Guard

**Context**: Must prevent multiple instances of the overlay from running simultaneously.

**Choice**: `QLocalServer` / `QLocalSocket` IPC pipe named `Pen11_SingleInstance_v1`.

**Alternatives Considered**:
- OS mutex via ctypes: Works but no communication back to existing instance
- File lock: Unreliable on Windows if process crashes without cleanup

**Rationale**: QLocalServer allows both preventing duplicates AND sending a wake-up signal to bring the existing instance to foreground.

---

## Decision — 2026-08-21: GC Throttling During Stroke Drawing

**Context**: GC pauses during active mouse strokes cause visible jank in freehand drawing.

**Choice**: `gc.disable()` in `mousePressEvent`, `gc.enable()` + `gc.collect(0)` in `mouseReleaseEvent`.

**Alternatives Considered**:
- gc.set_threshold() tuning: Still allows pauses mid-stroke
- Rust/C extension for drawing hot path: Way too complex

**Rationale**: Minimal intervention with maximum effect. Known fragile area — mouseRelease must always fire.

---

## Decision — 2026-08-21: D3D11 Backend for PyQt6 Rendering

**Context**: Default OpenGL backend on Windows has compatibility issues with transparent overlay windows and DPI scaling.

**Choice**: `QSG_RHI_BACKEND=d3d11` environment variable before app init.

**Alternatives Considered**:
- OpenGL: Tearing artifacts on some GPU drivers with translucent windows
- Software renderer: Too slow for 60fps stroke rendering

**Rationale**: D3D11 is the native Windows graphics API, gives best compatibility with Per-Monitor V2 DPI and translucent compositing.

---

## Decision — 2026-12-19: Win32 GWLP_HWNDPARENT Panel Ownership + Top-Down Chained Z-Order

**Context**: During `ToolMode.SELECT` drag, `OverlayWindow` legitimately accepts left-click activation (`MA_ACTIVATE`) for `Delete`/`Esc` focus. Without native ownership binding, Windows placed `OverlayWindow` above unparented Qt `Tool` panels until an async `enforce_z_order()` ran, making floating panels flicker/disappear. Conversely, Qt parent coupling hides floating panels when `OverlayWindow.hide()` runs.

**Choice**: Keep `Qt parent=None` for floating panels so `OverlayWindow.hide()` never hides them, bind Win32 `GWLP_HWNDPARENT` (`_set_win32_owner(panel, overlay)`) at startup/`WinIdChange`, and update `enforce_z_order()` to chain top-to-bottom (`HWND_TOPMOST` -> `prev_hwnd` via `_set_topmost_noactivate(..., insert_after=prev_hwnd)`).

**Rationale**: Enforces strict Z-order (`["sf", "tb", "ov"]`, `["hw", "tb", "ov"]`) in Win32 window manager atomically even during `WM_MOUSEACTIVATE`, eliminating selection flicker without disturbing Qt visibility independence.

---

## Decision — 2026-12-19: HiDPI Pixmap Drag Cache & O(1) Front-Eviction Spatial Offset

**Context**: Dragging 200 variable-pressure strokes in `SELECT` mode mutated and re-tessellated all vector paths on every mouse move (`56.87 ms/frame`), and `MAX_STROKES=50000` eviction forced a full 50k spatial grid + tile-cache rebuild (`~700 ms/stroke`).

**Choice**: Render selected strokes once on drag start into a bounded HiDPI `QPixmap` (`_prepare_selection_drag_cache`), translate only OBB + pixmap delta per move (`2.99 ms/frame`), and commit vector transforms once on release (`_apply_selection_drag_delta`). For `MAX_STROKES` eviction, use `_spatial_base_offset` (`_spatial_evict_front`) with incremental dirty-rect rebake + `_prune_undo_refs` index shifting.

**Rationale**: Preserves exact vector fidelity (including live stroke width updates during `'scale'`) while delivering 60-300+ FPS drag performance and O(1) amortized eviction at 50k strokes.

---

## Decision — 2026-12-19: v2.3.0 Release Alignment, Density State Preservation, and Static CI Parity

**Context**: Preparing `v2.3.0` (`2.3.0.0`) uncovered four accidental reset lines at the end of `ToolbarWindow._apply_viewport_density()` (`self._size_menus = []`, `self._density_mode = None`, `self._collapsed_target_height = 80`, `self._shape_icon_size = 24`) that wiped size menus and broke compact/ultra tiers, alongside swapped `Ctrl+Shift+1/2` docs, obsolete multi-monitor/`Direct3D11`/`Live Web Demo` copy, missing root `LICENSE`, and hardcoded `v2.2.0` workflow paths.

**Choice**: Removed the accidental resets in `ToolbarWindow._apply_viewport_density()`, bumped `version_info.txt` + `AppSystemTray._show_about()` to `v2.3.0`, added root MIT `LICENSE`, updated `.github/workflows/build.yml` (`requirements.txt`, dynamic `$tag`) and `deploy.yml` (`v2.3.0` mock routes), and synchronized `web/`, `README.md`, `docs/USER_GUIDE.md`, and `docs/PEN11_NOTION_GUIDE.md` with rebuilt binary sizes and SHA-256 checksums.

**Rationale**: Ensures executable UI behavior (`_size_menus` + compact/ultra pill sizes), website JSON-LD/downloads, and GitHub release/CI pipelines agree strictly without manual drift.
