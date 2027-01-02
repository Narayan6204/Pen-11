"""
Pen 11 — Settings Manager
Handles persistent storage of user preferences using a JSON file in %APPDATA%/Pen11/.
Uses pathlib, dirty tracking, and Windows AV-safe atomic replacement.
"""
import copy
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time

_logger = logging.getLogger('pen11')

VALID_SHAPES = frozenset({
    'Line', 'Arrow', 'Rectangle', 'Rounded Rectangle', 'Triangle', 'Circle'
})
_COLOR_RE = re.compile(r'#[0-9A-Fa-f]{6}')
_HOTKEY_MODS = frozenset({'CTRL', 'CONTROL', 'ALT', 'SHIFT', 'WIN', 'META', 'SUPER'})
_HOTKEY_KEYS = frozenset({
    '[', ']', '=', '+', '-', 'NUM+', 'NUM-', 'NUMPAD+', 'NUMPAD-',
    ',', '.', ';', '/', '\\', 'SPACE', 'UP', 'DOWN', 'LEFT', 'RIGHT',
    'HOME', 'END', 'PGUP', 'PGDN', 'DELETE', 'DEL', 'BACKSPACE',
    'ESC', 'ESCAPE', 'TAB', 'ENTER', 'RETURN',
})
_FKEY_RE = re.compile(r'^F(?:[1-9]|1[0-9]|2[0-4])$', re.ASCII)
_EXT_FKEY_RE = re.compile(r'^F(?:1[3-9]|2[0-4])$', re.ASCII)

STYLUS_BARREL_ACTION_OPTIONS = (
    ('none', 'Disabled (Pass Through)'),
    ('hold_eraser', 'Hold: Eraser (release restores)'),
    ('hold_highlighter', 'Hold: Highlighter (release restores)'),
    ('hold_select', 'Hold: Select / Lasso (release restores)'),
    ('toggle_eraser', 'Tap: Toggle Eraser / Previous'),
    ('undo', 'Tap: Undo'),
    ('redo', 'Tap: Redo'),
    ('palette', 'Tap: Toggle Color Palette'),
    ('clear', 'Tap: Clear Screen'),
)
VALID_STYLUS_BARREL_ACTIONS = frozenset(k for k, _lbl in STYLUS_BARREL_ACTION_OPTIONS)


def _is_valid_hotkey_chord(chord_str: str) -> bool:
    """Validate a hotkey chord (modifier + supported key, or standalone F13-F24)."""
    if not chord_str or len(chord_str) > 32:
        return False
    ku_full = chord_str.strip().upper()
    if _EXT_FKEY_RE.fullmatch(ku_full):
        return True
    if ku_full.endswith('++') and not ku_full.endswith('+++'):
        prefix = chord_str[:-2]
        parts = [p.strip() for p in prefix.split('+')] + ['+'] if prefix else []
    elif ku_full.endswith(('+NUM+', '+NUMPAD+')):
        prefix = chord_str[:-1]
        parts = [p.strip() for p in prefix.split('+')]
        if parts:
            parts[-1] = parts[-1] + '+'
    else:
        parts = [p.strip() for p in chord_str.split('+')]
    if len(parts) < 2 or any(not p for p in parts):
        return False
    mods = parts[:-1]
    if not all(m.upper() in _HOTKEY_MODS for m in mods):
        return False
    ku = parts[-1].upper()
    if ku in _HOTKEY_KEYS:
        return True
    if len(ku) == 1 and (('A' <= ku <= 'Z') or ('0' <= ku <= '9')):
        return True
    if _FKEY_RE.fullmatch(ku):
        return True
    return False
_EXE_NAME_RE = re.compile(r'^[A-Za-z0-9._ -]{1,80}\.exe$', re.IGNORECASE)
_SIZE_LIMITS = {
    'pen_size': (1, 30),
    'highlighter_size': (5, 80),
    'eraser_size': (10, 100),
}

DEFAULT_HOTKEY_BINDINGS = {
    'pen': 'Ctrl+1',
    'highlighter': 'Ctrl+2',
    'eraser': 'Ctrl+3',
    'select': 'Ctrl+Alt+S',
    'cursor_toggle': 'Ctrl+Shift+2',
    'visibility_toggle': 'Ctrl+Shift+1',
    'quit': 'Ctrl+Q',
    'undo': 'Ctrl+Z',
    'redo': 'Ctrl+Y',
    'redo_alt': 'Ctrl+Shift+Z',
    'clear': 'Ctrl+Shift+C',
    'size_up': 'Ctrl+]',
    'size_down': 'Ctrl+[',
    'palette': 'Ctrl+P',
    'background': 'Ctrl+B',
}

# Default settings — used when no settings file exists yet
DEFAULTS = {
    'pen_size': 5,
    'highlighter_size': 25,
    'eraser_size': 40,
    'pen_color': '#000000',
    'highlighter_color': '#FFCC00',
    'current_shape': 'Line',
    'scale_stroke_width': False,
    'global_tool_hotkeys': True,
    'tablet_foreground_mode': False,
    'tablet_foreground_mode_explicit': False,
    'stylus_button1_action': 'hold_eraser',
    'stylus_button2_action': 'undo',
    'hotkey_bindings': dict(DEFAULT_HOTKEY_BINDINGS),
    'hotkey_excluded_apps': [],
    'hotkey_schema': 2,
    'toolbar_x': None,  # None means "use default position"
    'toolbar_y': None,
}


class SettingsManager:
    def __init__(self):
        appdata = os.environ.get('APPDATA') or os.environ.get('LOCALAPPDATA')
        if not appdata:
            try:
                appdata = str(Path.home() / 'AppData' / 'Roaming')
            except (RuntimeError, OSError):
                appdata = (
                    os.environ.get('TEMP')
                    or os.environ.get('TMP')
                    or tempfile.gettempdir()
                )
        self._dir_path = Path(appdata) / 'Pen11'
        self._file_path = self._dir_path / 'settings.json'
        self._dir = str(self._dir_path)
        self._path = str(self._file_path)
        self._data = dict(DEFAULTS)
        self._data['hotkey_bindings'] = dict(DEFAULT_HOTKEY_BINDINGS)
        self._data['hotkey_excluded_apps'] = []
        self._last_flushed = None
        self._last_write_error = None
        self._load()

    def _load(self):
        """Load settings from disk, falling back to defaults for missing/corrupt keys."""
        try:
            if self._file_path.exists():
                saved = json.loads(self._file_path.read_text(encoding='utf-8'))
                if not isinstance(saved, dict):
                    raise ValueError("Settings file root is not a dict")
                for key, default_val in DEFAULTS.items():
                    self._data[key] = self._sanitize(key, saved.get(key, default_val))
                self._last_flushed = copy.deepcopy(self._data)
                # One-time migration: swap legacy Ctrl+Shift+1/2 defaults without touching custom bindings
                saved_schema = saved.get('hotkey_schema', 1)
                if not isinstance(saved_schema, int) or isinstance(saved_schema, bool) or saved_schema < 2:
                    hb = self._data.get('hotkey_bindings')
                    if (
                        isinstance(hb, dict)
                        and hb.get('cursor_toggle') == 'Ctrl+Shift+1'
                        and hb.get('visibility_toggle') == 'Ctrl+Shift+2'
                    ):
                        hb['cursor_toggle'] = 'Ctrl+Shift+2'
                        hb['visibility_toggle'] = 'Ctrl+Shift+1'
                    self._data['hotkey_schema'] = 2
                    self._flush(sync=True)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError, PermissionError, ValueError) as exc:
            _logger.warning("Settings load fallback to defaults (%s): %s", self._path, exc)
            self._data = dict(DEFAULTS)
            self._data['hotkey_bindings'] = dict(DEFAULT_HOTKEY_BINDINGS)
            self._data['hotkey_excluded_apps'] = []

    @staticmethod
    def _sanitize(key, value):
        """Return a valid value for a known setting, or its default."""
        default = DEFAULTS.get(key)
        if key in _SIZE_LIMITS:
            if isinstance(value, bool) or not isinstance(value, int):
                return default
            low, high = _SIZE_LIMITS[key]
            return value if low <= value <= high else default
        if key in ('pen_color', 'highlighter_color'):
            return value.upper() if isinstance(value, str) and _COLOR_RE.fullmatch(value) else default
        if key == 'current_shape':
            return value if value in VALID_SHAPES else default
        if key == 'hotkey_schema':
            return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else default
        if key in ('scale_stroke_width', 'global_tool_hotkeys', 'tablet_foreground_mode', 'tablet_foreground_mode_explicit'):
            return value if isinstance(value, bool) else default
        if key in ('stylus_button1_action', 'stylus_button2_action'):
            return value.strip().lower() if isinstance(value, str) and value.strip().lower() in VALID_STYLUS_BARREL_ACTIONS else default
        if key == 'hotkey_bindings':
            out = dict(DEFAULT_HOTKEY_BINDINGS)
            if isinstance(value, dict):
                for action_id, default_chord in DEFAULT_HOTKEY_BINDINGS.items():
                    cand = value.get(action_id, default_chord)
                    if isinstance(cand, str):
                        cleaned = cand.strip()
                        if cleaned == '' or _is_valid_hotkey_chord(cleaned):
                            out[action_id] = cleaned
            return out
        if key == 'hotkey_excluded_apps':
            if not isinstance(value, list):
                return []
            seen = set()
            out = []
            for item in value:
                if isinstance(item, str):
                    name = Path(item.strip()).name.lower()
                    if _EXE_NAME_RE.fullmatch(name) and name not in seen:
                        seen.add(name)
                        out.append(name)
            return out[:64]
        if key in ('toolbar_x', 'toolbar_y'):
            if value is None:
                return None
            if isinstance(value, int) and not isinstance(value, bool) and -32768 <= value <= 32768:
                return value
            return default
        return value if isinstance(value, (str, int, float, bool, type(None))) else default

    def _flush(self, sync=False):
        """Write current settings atomically; fsync only when sync=True (e.g. clean exit)."""
        needs_fsync = getattr(self, '_needs_fsync', False)
        if self._last_flushed == self._data and not (sync and needs_fsync):
            return
        tmp_name = None
        try:
            self._dir_path.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                'w',
                dir=self._dir,
                prefix='.settings.',
                suffix='.tmp',
                delete=False,
                encoding='utf-8',
            ) as f:
                tmp_name = f.name
                json.dump(self._data, f, indent=2)
                f.flush()
                if sync:
                    os.fsync(f.fileno())
            for attempt in range(3):
                try:
                    os.replace(tmp_name, self._path)
                    tmp_name = None
                    self._last_flushed = copy.deepcopy(self._data)
                    self._needs_fsync = not sync
                    self._last_write_error = None
                    break
                except PermissionError:
                    if attempt == 2:
                        raise
                    time.sleep(0.015)
        except (OSError, PermissionError, TypeError, ValueError) as exc:
            self._last_write_error = str(exc)
            _logger.warning("Failed to save settings to %s: %s", self._path, exc)
        finally:
            if tmp_name and os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def get(self, key):
        """Get a setting value, returning the default if the key is unknown."""
        val = self._data.get(key, DEFAULTS.get(key))
        return copy.deepcopy(val) if isinstance(val, (dict, list)) else val

    def set(self, key, value, sync=False):
        """Set a single setting and flush only if changed."""
        sanitized = self._sanitize(key, value)
        if key in self._data and self._data[key] == sanitized and self._last_flushed == self._data:
            return
        self._data[key] = sanitized
        self._flush(sync=sync)

    def set_many(self, updates: dict, sync=False):
        """Set multiple known/valid settings at once, flushing only once if changed."""
        changed = False
        for key, value in updates.items():
            if key not in DEFAULTS:
                continue
            sanitized = self._sanitize(key, value)
            if self._data.get(key) != sanitized:
                self._data[key] = sanitized
                changed = True
        if changed or (sync and (self._last_flushed != self._data or getattr(self, '_needs_fsync', False))):
            self._flush(sync=sync)

    def flush(self, sync=True):
        """Force flush pending settings if dirty or unsynced."""
        if self._last_flushed != self._data or (sync and getattr(self, '_needs_fsync', False)):
            self._flush(sync=sync)

    def all(self) -> dict:
        """Return a copy of all current settings."""
        return dict(self._data)
