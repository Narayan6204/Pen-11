"""
Pen 11 — A lightweight screen annotation tool optimized for Windows 11.
Supports pen, highlighter, eraser, shape detection, global shortcuts, and system tray.
"""
import sys
if sys.platform != "win32":
    print("This application is heavily optimized for Windows and uses Windows-specific APIs.")
    print("It will not run on macOS or Linux.")
    sys.exit(1)

import atexit
from collections import OrderedDict
import ctypes
from ctypes import wintypes
import datetime
import logging
from logging.handlers import RotatingFileHandler
import math
import os
from pathlib import Path
import threading
import time
import traceback

if sys.platform == "win32" and "QT_QPA_FONTDIR" not in os.environ:
    windows_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    if os.path.isdir(windows_fonts):
        os.environ["QT_QPA_FONTDIR"] = windows_fonts


def _setup_logging():
    """Configure bounded rotating file logging (%LOCALAPPDATA%/Pen11/pen11.log) with zero startup I/O."""
    logger = logging.getLogger("pen11")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or "."
        log_dir = Path(base) / "Pen11"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            log_dir / "pen11.log",
            maxBytes=256 * 1024,
            backupCount=2,
            encoding="utf-8",
            delay=True,
        )
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    except Exception:
        logger.addHandler(logging.NullHandler())
    if not getattr(sys, "frozen", False) and sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setLevel(logging.WARNING)
        sh.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
        logger.addHandler(sh)
    return logger


_logger = _setup_logging()
if __name__ == "__main__":
    def _early_excepthook(exc_type, exc_value, exc_tb):
        try:
            _logger.critical("Unhandled startup exception", exc_info=(exc_type, exc_value, exc_tb))
            for h in _logger.handlers:
                try:
                    h.flush()
                except Exception:
                    pass
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)
    sys.excepthook = _early_excepthook

from storage import (
    SettingsManager, DEFAULT_HOTKEY_BINDINGS,
    _FKEY_RE, _EXT_FKEY_RE,
    STYLUS_BARREL_ACTION_OPTIONS, VALID_STYLUS_BARREL_ACTIONS,
)
from process_manager import SingleInstanceGuard

# ── Windows 11 Optimization (Hardware & Process) ──
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_advapi32 = None
try:
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
except Exception:
    _advapi32 = None
_dwmapi = None
try:
    _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
except Exception:
    _dwmapi = None

_PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
_PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
_ProcessPowerThrottling = 4
_ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
_BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
_power_mode_state = {"idle": None, "has_set_info": False}


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.DWORD),
        ("ControlMask", wintypes.DWORD),
        ("StateMask", wintypes.DWORD),
    ]


def _set_idle_power_mode(idle: bool):
    """Toggle Windows 11 EcoQoS + priority between active drawing and idle cursor/hidden states."""
    idle_flag = bool(idle)
    if _power_mode_state["idle"] == idle_flag:
        return
    try:
        proc = _kernel32.GetCurrentProcess()
        prio = _BELOW_NORMAL_PRIORITY_CLASS if idle_flag else _ABOVE_NORMAL_PRIORITY_CLASS
        _kernel32.SetPriorityClass(proc, prio)
        if _power_mode_state["has_set_info"]:
            throttle = PROCESS_POWER_THROTTLING_STATE(
                _PROCESS_POWER_THROTTLING_CURRENT_VERSION,
                _PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
                _PROCESS_POWER_THROTTLING_EXECUTION_SPEED if idle_flag else 0,
            )
            _kernel32.SetProcessInformation(
                proc, _ProcessPowerThrottling, ctypes.byref(throttle), ctypes.sizeof(throttle)
            )
        _power_mode_state["idle"] = idle_flag
    except Exception:
        pass


if sys.platform == "win32":
    try:
        # 1. Silence verbose Qt pointer dispatch debug noise
        os.environ.setdefault("QT_LOGGING_RULES", "qt.pointer.dispatch=false")

        # 2. Enable Per-Monitor V2 DPI Awareness for crisp multi-monitor rendering
        try:
            _user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            _user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
            if not _user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                _user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-3))
        except Exception:
            try:
                _shcore = ctypes.WinDLL("shcore", use_last_error=True)
                _shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    _user32.SetProcessDPIAware()
                except Exception:
                    pass

        # 3. Typed kernel32 process priority & Windows 11 EcoQoS control
        _kernel32.GetCurrentProcess.argtypes = []
        _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        _kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        _kernel32.SetPriorityClass.restype = wintypes.BOOL
        if hasattr(_kernel32, "SetProcessInformation"):
            _kernel32.SetProcessInformation.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD
            ]
            _kernel32.SetProcessInformation.restype = wintypes.BOOL
            _power_mode_state["has_set_info"] = True
        _set_idle_power_mode(False)

        # 4. Explicit AppUserModelID to ensure Windows 11 pins and preserves tray icon & taskbar grouping
        try:
            _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            _shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
            _shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
            _shell32.SetCurrentProcessExplicitAppUserModelID("NarayanDev.Pen11.App.2.0")
        except Exception:
            pass
    except Exception as e:
        _logger.warning("Optimization setup failed: %s", e)

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QGridLayout, QSystemTrayIcon, QMenu, QFrame,
    QMessageBox, QScrollArea, QDialog, QCheckBox, QLineEdit, QComboBox,
    QPlainTextEdit,
)
from PyQt6.QtCore import (
    Qt, QPoint, QRect, QRectF, pyqtSignal, QObject, QTimer, QPointF,
    QPropertyAnimation, QVariantAnimation, QEasingCurve, QSize, QEvent,
    QAbstractNativeEventFilter, QtMsgType, qInstallMessageHandler
)
from PyQt6.QtGui import (
    QPainter, QPen, QColor, QPainterPath, QPainterPathStroker, QPixmap,
    QIcon, QCursor, QFont, QTransform, QPolygonF, QRadialGradient, QMouseEvent
)

# ── Windows API constants for click-through, non-activating UI, and Z-order ──
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED     = 0x00080000
WS_EX_NOACTIVATE  = 0x08000000
GWL_EXSTYLE       = -20
SWP_NOSIZE        = 0x0001
SWP_NOMOVE        = 0x0002
SWP_NOZORDER      = 0x0004
SWP_NOACTIVATE    = 0x0010
SWP_FRAMECHANGED  = 0x0020
HWND_TOPMOST      = -1
HWND_MESSAGE      = -3
WM_MOUSEACTIVATE  = 0x0021
WM_POINTERACTIVATE = 0x024B
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_UNLOCK = 0x8
MA_ACTIVATE       = 1
MA_NOACTIVATE     = 3
PA_ACTIVATE       = 1
PA_NOACTIVATE     = 3
ERROR_HOTKEY_ALREADY_REGISTERED = 1409
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TokenElevation = 20
_WM_TASKBAR_CREATED = _user32.RegisterWindowMessageW("TaskbarCreated") if sys.platform == "win32" else 0

_GetWindowLong = _user32.GetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else _user32.GetWindowLongW
_SetWindowLong = _user32.SetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else _user32.SetWindowLongW
_GetWindowLong.argtypes = [wintypes.HWND, wintypes.INT]
_GetWindowLong.restype = wintypes.LPARAM
_SetWindowLong.argtypes = [wintypes.HWND, wintypes.INT, wintypes.LPARAM]
_SetWindowLong.restype = wintypes.LPARAM
_WindowFromPoint = _user32.WindowFromPoint
_PostMessage = _user32.PostMessageW
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL
_WindowFromPoint.argtypes = [wintypes.POINT]
_WindowFromPoint.restype = wintypes.HWND
_PostMessage.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_PostMessage.restype = wintypes.BOOL
_user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND,
    wintypes.INT, wintypes.INT, wintypes.INT, wintypes.INT, wintypes.UINT,
]
_user32.SetWindowPos.restype = wintypes.BOOL
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.IsWindowEnabled.argtypes = [wintypes.HWND]
_user32.IsWindowEnabled.restype = wintypes.BOOL
_user32.RealChildWindowFromPoint.argtypes = [wintypes.HWND, wintypes.POINT]
_user32.RealChildWindowFromPoint.restype = wintypes.HWND
_user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.ScreenToClient.restype = wintypes.BOOL
_user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetAncestor.restype = wintypes.HWND
if _dwmapi is not None:
    try:
        _dwmapi.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD
        ]
        _dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
    except Exception:
        _dwmapi = None
_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.SetForegroundWindow.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
_user32.VkKeyScanW.restype = ctypes.c_short
_user32.VkKeyScanExW.argtypes = [wintypes.WCHAR, wintypes.HKL]
_user32.VkKeyScanExW.restype = ctypes.c_short
_user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
_user32.GetKeyboardLayout.restype = wintypes.HKL
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, wintypes.UINT]
_user32.ChildWindowFromPointEx.restype = wintypes.HWND

_user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetWindow.restype = wintypes.HWND
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.SetWindowDisplayAffinity.restype = wintypes.BOOL

_user32.RegisterHotKey.argtypes = [wintypes.HWND, wintypes.INT, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, wintypes.INT]
_user32.UnregisterHotKey.restype = wintypes.BOOL
_user32.SetPropW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.HANDLE]
_user32.SetPropW.restype = wintypes.BOOL
_user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
_user32.SetParent.restype = wintypes.HWND
_user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_user32.RegisterWindowMessageW.restype = wintypes.UINT
_user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
_user32.MessageBoxW.restype = wintypes.INT
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
_kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
_kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_kernel32.Process32FirstW.restype = wintypes.BOOL
_kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
_kernel32.Process32NextW.restype = wintypes.BOOL
if _advapi32 is not None:
    try:
        _advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
        _advapi32.OpenProcessToken.restype = wintypes.BOOL
        _advapi32.GetTokenInformation.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
        ]
        _advapi32.GetTokenInformation.restype = wintypes.BOOL
    except Exception:
        _advapi32 = None
_wtsapi32 = None
try:
    _wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
    _wtsapi32.WTSRegisterSessionNotification.argtypes = [wintypes.HWND, wintypes.DWORD]
    _wtsapi32.WTSRegisterSessionNotification.restype = wintypes.BOOL
    _wtsapi32.WTSUnRegisterSessionNotification.argtypes = [wintypes.HWND]
    _wtsapi32.WTSUnRegisterSessionNotification.restype = wintypes.BOOL
except Exception:
    _wtsapi32 = None

WM_HOTKEY = 0x0312
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207
WM_XBUTTONDOWN = 0x020B
WM_POINTERDOWN = 0x0246
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Tablet service property for Windows Ink to disable 300ms hold delay & flicks
TABLET_DISABLE_PRESSANDHOLD = 0x00000001
TABLET_DISABLE_PENTAPFEEDBACK = 0x00000008
TABLET_DISABLE_FLICKS = 0x00010000
TABLET_SERVICE_PROPERTY_FLAGS = TABLET_DISABLE_PRESSANDHOLD | TABLET_DISABLE_PENTAPFEEDBACK | TABLET_DISABLE_FLICKS

WDA_EXCLUDEFROMCAPTURE = 0x00000011
GA_ROOT = 2
_GWLP_HWNDPARENT = -8


def _is_finite_pt(pt):
    return pt is not None and math.isfinite(pt.x()) and math.isfinite(pt.y())


def _is_finite_rect(rect):
    return (
        rect is not None
        and math.isfinite(rect.left())
        and math.isfinite(rect.right())
        and math.isfinite(rect.top())
        and math.isfinite(rect.bottom())
    )


def _valid_hwnd(widget):
    """Return a valid native Win32 HWND for widget, or None in offscreen/destroyed states."""
    if sys.platform != "win32" or widget is None:
        return None
    if not widget.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return None
    hwnd = int(widget.winId())
    return hwnd if hwnd and _user32.IsWindow(hwnd) else None


def _set_win32_owner(widget, owner_widget):
    """Bind Win32 HWND ownership so floating panels always stay above owner without Qt hide coupling."""
    if sys.platform != "win32" or widget is None or owner_widget is None:
        return False
    hwnd = _valid_hwnd(widget)
    owner_hwnd = _valid_hwnd(owner_widget)
    if hwnd and owner_hwnd and hwnd != owner_hwnd:
        try:
            _SetWindowLong(hwnd, _GWLP_HWNDPARENT, owner_hwnd)
            return True
        except Exception:
            pass
    return False

def _apply_win32_exstyle(widget, add_flags=0, remove_flags=0, insert_after=None):
    """Update Win32 extended styles and flush frame/topmost state only when needed."""
    hwnd = _valid_hwnd(widget)
    if not hwnd:
        return False
    ex_style = _GetWindowLong(hwnd, GWL_EXSTYLE)
    new_style = (ex_style | add_flags) & ~remove_flags
    style_changed = new_style != ex_style
    if style_changed:
        _SetWindowLong(hwnd, GWL_EXSTYLE, new_style)
    if not style_changed and insert_after is None:
        return True
    swp_flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    if style_changed:
        swp_flags |= SWP_FRAMECHANGED
    after_hwnd = HWND_TOPMOST if insert_after == HWND_TOPMOST else (insert_after or 0)
    if insert_after is None:
        swp_flags |= SWP_NOZORDER
    _user32.SetWindowPos(hwnd, after_hwnd, 0, 0, 0, 0, swp_flags)
    return True

def _set_topmost_noactivate(widget, insert_after=HWND_TOPMOST):
    """Re-assert HWND_TOPMOST (or chain below insert_after) on a visible native window without stealing focus."""
    if widget is None or not widget.isVisible():
        return None
    hwnd = _valid_hwnd(widget)
    if hwnd:
        after = HWND_TOPMOST if insert_after == HWND_TOPMOST else insert_after
        _user32.SetWindowPos(hwnd, after, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        return hwnd
    return None

def _handle_noactivate_native_event(event_type, message):
    """Reject OS mouse/pointer activation (MA_NOACTIVATE / PA_NOACTIVATE) on floating UI panels."""
    if message and event_type == b"windows_generic_MSG":
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_MOUSEACTIVATE:
            return True, MA_NOACTIVATE
        if msg.message == WM_POINTERACTIVATE:
            return True, PA_NOACTIVATE
    return None

def exclude_from_capture(widget, enabled=True):
    """Exclude UI widget from screen capture/recording (OBS, Teams, Discord, Zoom) on Windows 10/11."""
    if sys.platform == "win32":
        try:
            hwnd = _valid_hwnd(widget)
            if hwnd:
                state = (hwnd, bool(enabled))
                if getattr(widget, "_wda_capture_state", None) == state:
                    return
                _user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE if enabled else 0)
                widget._wda_capture_state = state
        except Exception:
            pass


class _ButtonOpacityState:
    """Lightweight state shim replacing per-button QGraphicsOpacityEffect for zero GPU/FBO overhead."""
    __slots__ = ("_opacity",)

    def __init__(self, opacity=1.0):
        self._opacity = float(opacity)

    def opacity(self):
        return self._opacity

    def setOpacity(self, value):
        self._opacity = float(value)


def _safe_screen_rect(screen=None, pos=None, available=True):
    """Return a valid screen QRect, falling back to 1920x1080 if Qt reports no active screen."""
    target = screen
    if target is None and pos is not None:
        target = QApplication.screenAt(pos)
    if target is None:
        target = QApplication.primaryScreen()
    if target is not None:
        return target.availableGeometry() if available else target.geometry()
    return QRect(0, 0, 1920, 1080)


def _sync_native_hwnd_props(widget, ensure_created=False):
    """Apply Windows Ink press-and-hold / flick suppression property cleanly to a valid HWND."""
    if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return False
    if ensure_created and widget is not None:
        try:
            int(widget.winId())
        except Exception:
            return False
    hwnd = _valid_hwnd(widget)
    if not hwnd:
        return False
    try:
        ok = bool(_user32.SetPropW(hwnd, "MicrosoftTabletPenServiceProperty", TABLET_SERVICE_PROPERTY_FLAGS))
        if not ok:
            _logger.warning("SetPropW failed for %s (err=%d)", widget.__class__.__name__, ctypes.get_last_error())
        return ok
    except Exception as e:
        _logger.warning("Failed to set tablet property on %s: %s", widget.__class__.__name__, e)
        return False


def _get_hwnd_exe_name(hwnd):
    """Return lowercase executable basename for hwnd, or '' if unavailable."""
    if sys.platform != "win32" or not hwnd:
        return ""
    proc_handle = None
    try:
        pid = wintypes.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value or pid.value == os.getpid():
            return ""
        proc_handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not proc_handle:
            return ""
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if _kernel32.QueryFullProcessImageNameW(proc_handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name.lower()
    except Exception:
        return ""
    finally:
        if proc_handle:
            _kernel32.CloseHandle(proc_handle)
    return ""


def _is_process_elevated(pid=None):
    """Return True if process (default: current) has an elevated token, False otherwise."""
    if sys.platform != "win32" or _advapi32 is None:
        return False
    proc_handle = None
    owns_proc = False
    token = wintypes.HANDLE()
    try:
        target_pid = os.getpid() if pid is None else int(pid)
        if target_pid == os.getpid():
            proc_handle = _kernel32.GetCurrentProcess()
        else:
            proc_handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, target_pid)
            owns_proc = True
        if not proc_handle:
            return False
        if not _advapi32.OpenProcessToken(proc_handle, TOKEN_QUERY, ctypes.byref(token)):
            return False
        elev = wintypes.DWORD(0)
        ret_len = wintypes.DWORD(0)
        ok = _advapi32.GetTokenInformation(
            token, TokenElevation, ctypes.byref(elev), ctypes.sizeof(elev), ctypes.byref(ret_len)
        )
        return bool(ok and elev.value != 0)
    except Exception:
        return False
    finally:
        if token and token.value:
            _kernel32.CloseHandle(token)
        if proc_handle and owns_proc:
            _kernel32.CloseHandle(proc_handle)


_TABLET_DRIVER_EXES = frozenset({
    "gaomontablet.exe", "tabletdriver.exe", "tabletserver.exe",
    "wacom_tablet.exe", "wacom_tabletuser.exe", "wacomdesktopcenter.exe",
    "huiontablet.exe", "huiontabletdriver.exe", "huionserver.exe",
    "pentablet.exe", "pentabletdriver.exe", "xp-pen.exe", "xppentablet.exe",
    "otd.daemon.exe", "opentabletdriver.daemon.exe", "veikk.exe", "ugee.exe",
})


def _has_running_tablet_driver():
    """Return True if a known Windows pen tablet driver process is currently running."""
    if sys.platform != "win32":
        return False
    TH32CS_SNAPPROCESS = 0x00000002

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    snap = None
    try:
        snap = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return False
        pe = _PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _kernel32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            if pe.szExeFile.lower() in _TABLET_DRIVER_EXES:
                return True
            ok = _kernel32.Process32NextW(snap, ctypes.byref(pe))
    except Exception:
        return False
    finally:
        if snap and snap != ctypes.c_void_p(-1).value:
            _kernel32.CloseHandle(snap)
    return False


_SYSTEM_EXES = frozenset({
    "dwm.exe", "csrss.exe", "lsass.exe", "smss.exe", "services.exe", "wininit.exe", "winlogon.exe",
})


def _is_hwnd_elevated(hwnd):
    if sys.platform != "win32" or not hwnd:
        return False
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value or pid.value == os.getpid():
        return False
    if _is_process_elevated(pid.value):
        return True
    # Medium-IL processes receive ERROR_ACCESS_DENIED (5) on OpenProcessToken for High-IL desktop windows
    if not _is_process_elevated() and _advapi32 is not None:
        proc_handle = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid.value))
        if proc_handle:
            token = wintypes.HANDLE()
            try:
                ok_t = _advapi32.OpenProcessToken(proc_handle, TOKEN_QUERY, ctypes.byref(token))
                if not ok_t and ctypes.get_last_error() == 5:
                    return _get_hwnd_exe_name(hwnd) not in _SYSTEM_EXES
                if ok_t and token and token.value:
                    _kernel32.CloseHandle(token)
            except Exception:
                pass
            finally:
                _kernel32.CloseHandle(proc_handle)
    return False


def _flush_log_handlers():
    for h in _logger.handlers:
        try:
            h.flush()
        except Exception:
            pass


def _install_crash_hook():
    """Persist unexpected unhandled exceptions (main, threads, Qt warnings) to rotating log."""
    def _log_exc(exc_type, exc_value, exc_tb):
        try:
            _logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
            _flush_log_handlers()
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    def _log_thread_exc(args):
        try:
            _logger.critical(
                "Unhandled thread exception in %s",
                getattr(args.thread, "name", "unknown"),
                exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
            )
            _flush_log_handlers()
        except Exception:
            pass

    def _qt_msg_handler(msg_type, _ctx, message):
        try:
            if msg_type == QtMsgType.QtFatalMsg:
                _logger.critical("Qt fatal: %s", message)
                _flush_log_handlers()
            elif msg_type == QtMsgType.QtCriticalMsg:
                _logger.error("Qt critical: %s", message)
                _flush_log_handlers()
            elif msg_type == QtMsgType.QtWarningMsg:
                _logger.warning("Qt warning: %s", message)
        except Exception:
            pass

    sys.excepthook = _log_exc
    threading.excepthook = _log_thread_exc
    qInstallMessageHandler(_qt_msg_handler)

# ── Enumerations ──
class ToolMode:
    PEN = 0
    HIGHLIGHTER = 1
    ERASER = 2
    CURSOR = 3
    SHAPE = 4
    SELECT = 5

class ShapeType:
    LINE = "Line"
    ARROW = "Arrow"
    RECTANGLE = "Rectangle"
    ROUNDED_RECTANGLE = "Rounded Rectangle"
    TRIANGLE = "Triangle"
    CIRCLE = "Circle"

class BackgroundMode:
    TRANSPARENT = 0
    WHITEBOARD = 1
    BLACKBOARD = 2

# ── Color palette ──
COLORS = [
    "#000000", "#FFFFFF", "#717171", "#FF3B30",
    "#FF9500", "#FFCC00", "#4CD964", "#5AC8FA",
    "#007AFF", "#5856D6", "#FF2D55", "#A2845E"
]

COLOR_NAMES = {
    "#000000": "Black", "#FFFFFF": "White", "#717171": "Gray", "#FF3B30": "Red",
    "#FF9500": "Orange", "#FFCC00": "Yellow", "#4CD964": "Green", "#5AC8FA": "Light Blue",
    "#007AFF": "Blue", "#5856D6": "Purple", "#FF2D55": "Pink", "#A2845E": "Brown"
}

# ── Signals ──
class ShortcutSignals(QObject):
    switch_pen          = pyqtSignal()
    switch_highlighter  = pyqtSignal()
    switch_eraser       = pyqtSignal()
    switch_cursor       = pyqtSignal()
    toggle_cursor_mode  = pyqtSignal()
    clear_screen        = pyqtSignal()
    undo                = pyqtSignal()
    redo                = pyqtSignal()
    change_color        = pyqtSignal(str)
    toggle_background   = pyqtSignal()
    background_changed  = pyqtSignal(int)
    toggle_visibility   = pyqtSignal()
    visibility_changed  = pyqtSignal(bool)
    exit_app            = pyqtSignal()
    change_pen_size     = pyqtSignal(int)
    change_highlighter_size = pyqtSignal(int)
    change_eraser_size  = pyqtSignal(int)
    size_changed        = pyqtSignal(str, int)
    increment_size      = pyqtSignal()
    decrement_size      = pyqtSignal()
    toolbar_expanded    = pyqtSignal()   # Fired when toolbar finishes expanding
    toggle_color_palette = pyqtSignal()
    switch_shape        = pyqtSignal(str)
    switch_select       = pyqtSignal()
    toolbar_moved       = pyqtSignal(QPoint)
    dismiss_transient_flyouts = pyqtSignal()
    toggle_help         = pyqtSignal()
    toggle_scale_stroke_width = pyqtSignal(bool)
    toggle_tablet_foreground_mode = pyqtSignal(bool)
    open_settings_dialog = pyqtSignal()


# ── Reusable Widgets ──

class _FadeTooltipEventFilter(QObject):
    """Single shared eventFilter replacing 4 per-button closure overrides."""

    def __init__(self, tip_widget):
        super().__init__(tip_widget)
        self._tip = tip_widget

    def eventFilter(self, watched, event):
        tip = getattr(self, "_tip", None)
        if tip is None or FadeTooltip._instance is not tip:
            return False
        etype = event.type()
        if etype == QEvent.Type.Enter:
            t = getattr(watched, "_fade_tooltip_text", "")
            if t:
                tip.schedule_show(t, QCursor.pos())
        elif etype == QEvent.Type.Leave:
            t = getattr(watched, "_fade_tooltip_text", "")
            if tip._pending_text == t:
                tip.cancel()
        elif etype == QEvent.Type.MouseButtonPress:
            tip.hide_immediately()
        elif etype == QEvent.Type.Hide:
            t = getattr(watched, "_fade_tooltip_text", "")
            if tip._pending_text == t:
                tip.hide_immediately()
        return False


class FadeTooltip(QWidget):
    """
    A custom tooltip that fades in smoothly and fades out without blinking.
    Replaces the default Qt tooltip which flickers when the cursor moves near edges.
    Uses native windowOpacity (zero QGraphicsEffect / FBO allocations).
    """
    _instance = None

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def active_instance(cls):
        return cls._instance

    @classmethod
    def shutdown(cls):
        inst = cls._instance
        cls._instance = None
        if inst is not None:
            try:
                if getattr(inst, "_event_filter", None) is not None:
                    inst._event_filter._tip = None
                inst.hide_immediately()
                inst.close()
                inst.deleteLater()
            except Exception:
                pass

    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.ToolTip |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowTransparentForInput |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self._anim_state = 0  # 0=hidden, 1=fading_in, 2=visible, 3=fading_out

        self._label = QLabel(self)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet("color: white; font-size: 12px; padding: 4px 8px;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._label)

        self.setWindowOpacity(0.0)
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._anim.finished.connect(self._on_anim_finished)

        # Delay timer: tooltip only shows after cursor rests 500ms on a button
        self._show_delay = QTimer(self)
        self._show_delay.setSingleShot(True)
        self._show_delay.timeout.connect(self._do_show)
        self._pending_pos = None
        self._pending_text = None
        self._event_filter = _FadeTooltipEventFilter(self)

    def schedule_show(self, text, global_pos):
        self._pending_text = text
        self._pending_pos = global_pos
        self._show_delay.start(500)

    def cancel(self):
        self._show_delay.stop()
        self._pending_text = None
        self._fade_out()

    def hide_immediately(self):
        """Immediately stop all timers, animations, and hide the tooltip window without delay."""
        self._show_delay.stop()
        self._pending_text = None
        self._pending_pos = None
        self._anim.stop()
        self._anim_state = 0
        self.setWindowOpacity(0.0)
        super().hide()

    def showEvent(self, event):
        super().showEvent(event)
        exclude_from_capture(self)
        _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._bg_path_size = None
            self._bg_path = None
            self.update()
        elif event.type() == QEvent.Type.WinIdChange:
            exclude_from_capture(self)
        super().changeEvent(event)

    def _do_show(self):
        if not self._pending_text or not self._pending_pos:
            return
        self._label.setText(self._pending_text)
        self.adjustSize()
        x = self._pending_pos.x() + 16
        y = self._pending_pos.y() - self.height() // 2

        # Clamp inside the current screen bounds
        avail = _safe_screen_rect(pos=self._pending_pos, available=True)
        x = max(avail.left() + 4, min(avail.right() - self.width() - 4, x))
        y = max(avail.top() + 4, min(avail.bottom() - self.height() - 4, y))

        self.move(x, y)
        self._anim_state = 1
        self._anim.stop()
        self.setWindowOpacity(0.0)
        super().show()
        _set_topmost_noactivate(self)
        self._anim.setDuration(150)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _fade_out(self):
        if self._anim_state in (0, 3):
            return
        self._anim_state = 3
        self._anim.stop()
        self._anim.setDuration(100)
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _on_anim_finished(self):
        if self._anim_state == 1:
            self._anim_state = 2
        elif self._anim_state == 3:
            self._anim_state = 0
            self.setWindowOpacity(0.0)
            super().hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(51, 51, 51, 230))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(self.rect(), 5, 5)
        finally:
            if painter.isActive():
                painter.end()


def _install_fade_tooltip(widget, text):
    """Attach FadeTooltip without per-widget closures or native tooltip flicker."""
    widget.setToolTip("")
    widget._fade_tooltip_text = text
    if getattr(widget, '_fade_tooltip_installed', False):
        return
    widget._fade_tooltip_installed = True
    widget.installEventFilter(FadeTooltip.instance()._event_filter)


class SizeFeedback(QWidget):
    """Temporary, non-interactive size badge shown beside the active tool."""
    def __init__(self):
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.Tool |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowTransparentForInput |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)

        self._label = QLabel(self)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setStyleSheet(
            "QLabel {"
            "background-color: #333333; color: white; border: 1px solid #555555;"
            "border-radius: 8px; padding: 4px 8px; font-size: 12px;"
            "}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def showEvent(self, event):
        super().showEvent(event)
        exclude_from_capture(self)
        _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._bg_path_size = None
            self._bg_path = None
            self.update()
        elif event.type() == QEvent.Type.WinIdChange:
            exclude_from_capture(self)
        super().changeEvent(event)

    def show_for(self, tool_name, size, anchor):
        self._label.setText(f"{tool_name}: {size} px")
        self.adjustSize()

        anchor_pos = anchor.mapToGlobal(QPoint(0, 0))
        anchor_rect = QRect(anchor_pos, anchor.size())
        available = _safe_screen_rect(pos=anchor_rect.center(), available=True)
        gap = 8
        x = anchor_rect.left() - self.width() - gap
        if x < available.left():
            x = anchor_rect.right() + gap
        y = anchor_rect.center().y() - self.height() // 2
        x = max(available.left(), min(x, available.right() - self.width()))
        y = max(available.top(), min(y, available.bottom() - self.height()))

        self.move(x, y)
        if not self.isVisible():
            self.show()
        self.raise_()
        _set_topmost_noactivate(self)
        self._hide_timer.start(900)

    def hide_immediately(self):
        self._hide_timer.stop()
        self.hide()

    def closeEvent(self, event):
        if getattr(self, '_hide_timer', None) is not None:
            self._hide_timer.stop()
        super().closeEvent(event)


class HoldButton(QPushButton):
    """QPushButton that emits hold_triggered after a long press (400ms)."""
    hold_triggered = pyqtSignal()

    def __init__(self, icon, tooltip, parent=None):
        super().__init__(icon, parent)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.hold_timer = QTimer(self)
        self.hold_timer.setSingleShot(True)
        self.hold_timer.timeout.connect(self._on_hold)
        self._held = False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._held = False
            self.hold_timer.start(400)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.hold_timer.stop()
            if self._held:
                self._held = False
                self.setDown(False)
                event.accept()  # Suppress clicked signal after hold action triggered
                return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self.hold_timer.stop()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.hold_timer.stop()
        super().hideEvent(event)

    def _on_hold(self):
        self._held = True
        self.hold_triggered.emit()


def create_shape_icon(shape_type, size=32):
    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.setDevicePixelRatio(float(scale))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if size != 32:
        painter.scale(size / 32.0, size / 32.0)

    # Use a crisp dark gray for icons
    pen = QPen(QColor("#333333"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if shape_type == ShapeType.LINE:
        painter.drawLine(6, 26, 26, 6)
    elif shape_type == ShapeType.ARROW:
        painter.drawLine(6, 26, 24, 8)
        painter.drawLine(24, 8, 14, 8)
        painter.drawLine(24, 8, 24, 18)
    elif shape_type == ShapeType.RECTANGLE:
        painter.drawRect(6, 8, 20, 16)
    elif shape_type == ShapeType.ROUNDED_RECTANGLE:
        painter.drawRoundedRect(6, 8, 20, 16, 4, 4)
    elif shape_type == ShapeType.CIRCLE:
        painter.drawEllipse(4, 4, 24, 24)
    elif shape_type == ShapeType.TRIANGLE:
        path = QPainterPath()
        path.moveTo(16, 6)
        path.lineTo(28, 26)
        path.lineTo(4, 26)
        path.closeSubpath()
        painter.drawPath(path)

    painter.end()
    return QIcon(pixmap)


class FloatingPanel(QWidget):
    """Reusable base for floating toolboxes with smooth windowOpacity fade and drag support."""
    def __init__(self, signals=None, parent=None):
        super().__init__(parent)
        self.signals = signals
        self.has_been_dragged = False
        self._press_mouse_global = None
        self._press_window_pos = None
        self._fade_state = 0  # 0=hidden, 1=fading_in, 2=visible, 3=fading_out

        self.setWindowFlags(
            Qt.WindowType.Tool |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)

        self._opacity_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._opacity_anim.finished.connect(self._on_fade_finished)
        self._bg_path_size = None
        self._bg_path = None
        self._size_menus = []
        self._density_mode = None
        self._collapsed_target_height = 80
        self._shape_icon_size = 24

    def fade_in(self, duration=180):
        if self._fade_state in (1, 2):
            return
        
        start_opacity = 0.0 if self._fade_state == 0 else self.windowOpacity()
        
        self._fade_state = 1
        self._opacity_anim.stop()
        self.setWindowOpacity(start_opacity)
        super().show()
        self.raise_()
        self._opacity_anim.setDuration(duration)
        self._opacity_anim.setStartValue(start_opacity)
        self._opacity_anim.setEndValue(1.0)
        self._opacity_anim.start()

    def fade_out(self, duration=120):
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.hide_immediately()
        if self._fade_state in (0, 3):
            return
        self._fade_state = 3
        self._opacity_anim.stop()
        self._opacity_anim.setDuration(duration)
        self._opacity_anim.setStartValue(self.windowOpacity())
        self._opacity_anim.setEndValue(0.0)
        self._opacity_anim.start()

    def showEvent(self, event):
        super().showEvent(event)
        exclude_from_capture(self)
        _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._bg_path_size = None
            self._bg_path = None
            self.update()
        elif event.type() == QEvent.Type.WinIdChange:
            exclude_from_capture(self)
        super().changeEvent(event)

    def nativeEvent(self, event_type, message):
        handled = _handle_noactivate_native_event(event_type, message)
        if handled is not None:
            return handled
        return False, 0

    def closeEvent(self, event):
        if getattr(self, '_opacity_anim', None) is not None:
            self._opacity_anim.stop()
        super().closeEvent(event)

    def instant_hide(self):
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.hide_immediately()
        self._opacity_anim.stop()
        self._fade_state = 0
        self.setWindowOpacity(0.0)  # prevent single-frame flash if hiding mid-fade
        super().hide()

    def _on_fade_finished(self):
        if self._fade_state == 1:
            self._fade_state = 2
        elif self._fade_state == 3:
            self._fade_state = 0
            self.setWindowOpacity(0.0)
            super().hide()

    @staticmethod
    def _smart_position(popup_widget, anchor_widget, prefer_left=True, gap=5):
        """Calculates exact auto-flipped and taskbar-safe coordinates for popups."""
        popup_widget.adjustSize()
        w = max(popup_widget.width(), popup_widget.sizeHint().width())
        h = max(popup_widget.height(), popup_widget.sizeHint().height())

        btn_global = anchor_widget.mapToGlobal(QPoint(0, 0))
        btn_rect = QRect(btn_global, anchor_widget.size())
        screen = (
            QApplication.screenAt(btn_rect.center())
            or QApplication.screenAt(QCursor.pos())
            or QApplication.primaryScreen()
        )
        avail = _safe_screen_rect(screen=screen, available=True)
        margin = 4

        left_x = btn_rect.left() - w - gap
        right_x = btn_rect.right() + gap

        if prefer_left:
            if left_x >= avail.left() + margin:
                target_x = left_x
            elif right_x + w <= avail.right() - margin:
                target_x = right_x
            else:
                target_x = max(avail.left() + margin, min(avail.right() - w - margin, left_x))
        else:
            if right_x + w <= avail.right() - margin:
                target_x = right_x
            elif left_x >= avail.left() + margin:
                target_x = left_x
            else:
                target_x = max(avail.left() + margin, min(avail.right() - w - margin, right_x))

        ideal_y = btn_rect.center().y() - h // 2
        min_y = avail.top() + margin
        max_y = avail.bottom() - h - margin
        target_y = min_y if max_y < min_y else max(min_y, min(ideal_y, max_y))

        return QPoint(target_x, target_y)

    @staticmethod
    def _move_clamped_draggable(target_widget, unconstrained_pos, margin=4):
        """Clamp target_widget onto its target screen's available work area."""
        w = max(target_widget.width(), target_widget.sizeHint().width())
        h = max(target_widget.height(), target_widget.sizeHint().height())
        screen = (
            QApplication.screenAt(QRect(unconstrained_pos, QSize(w, h)).center())
            or QApplication.screenAt(QCursor.pos())
            or QApplication.primaryScreen()
        )
        avail = _safe_screen_rect(screen=screen, available=True)
        cx = max(avail.left() + margin, min(avail.right() - w - margin, unconstrained_pos.x()))
        cy = max(avail.top() + margin, min(avail.bottom() - h - margin, unconstrained_pos.y()))
        target_widget.move(QPoint(cx, cy))

    @staticmethod
    def _snap_or_detach_palette(panel):
        """Dock palette if dropped within 35px of docked anchor; otherwise mark detached & avoid overlap."""
        toolbar = getattr(panel, 'toolbar', None)
        if not toolbar or panel.__class__.__name__ != 'FloatingColorPalette':
            return
        docked_pos = FloatingPanel._smart_position(panel, toolbar.btn_palette, prefer_left=True, gap=5)
        dist = math.hypot(panel.x() - docked_pos.x(), panel.y() - docked_pos.y())
        if dist <= 35:
            panel.is_detached = False
            panel.has_been_dragged = False
            panel.move(docked_pos)
            return
        panel.is_detached = True
        if panel.geometry().intersects(toolbar.geometry()):
            screen = QApplication.screenAt(panel.geometry().center()) or QApplication.primaryScreen()
            avail = _safe_screen_rect(screen=screen, available=True)
            margin = 4
            t_geom = toolbar.geometry()
            left_x = t_geom.left() - panel.width() - 5
            right_x = t_geom.right() + 5
            if left_x >= avail.left() + margin:
                panel.move(left_x, panel.y())
            elif right_x + panel.width() <= avail.right() - margin:
                panel.move(right_x, panel.y())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_mouse_global = event.globalPosition().toPoint()
            self._press_window_pos = self.pos()
            if hasattr(self, 'signals') and self.signals and hasattr(self.signals, 'dismiss_transient_flyouts'):
                self.signals.dismiss_transient_flyouts.emit()
            tip = FadeTooltip.active_instance()
            if tip is not None:
                tip.hide_immediately()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_mouse_global is not None and self._press_window_pos is not None:
            mouse_vector = event.globalPosition().toPoint() - self._press_mouse_global
            FloatingPanel._move_clamped_draggable(self, self._press_window_pos + mouse_vector)
            self.has_been_dragged = True
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton or self._press_mouse_global is not None:
            self._press_mouse_global = None
            self._press_window_pos = None
            FloatingPanel._snap_or_detach_palette(self)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            sz = self.size()
            if self._bg_path_size != sz or self._bg_path is None:
                path = QPainterPath()
                path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 20, 20)
                self._bg_path = path
                self._bg_path_size = sz
            painter.fillPath(self._bg_path, QColor('#F5E8D5'))
            painter.setPen(QPen(QColor('#D6C3A1'), 1))
            painter.drawPath(self._bg_path)
        finally:
            if painter.isActive():
                painter.end()


TOOLBAR_STYLESHEET = """
    QPushButton {
        background-color: #E6D5B8; color: #333333;
        border: none; border-radius: 18px; font-size: 18px;
    }
    QPushButton:hover { background-color: #D6C3A1; }
    QPushButton:pressed { background-color: #C6B18D; }
    QPushButton[cursorMuted="true"] {
        background-color: #EDE1CE;
        color: rgba(51, 51, 51, 173);
    }
    QPushButton#activeTool { background-color: #B5A07A; border: 2px solid #555555; }
    QPushButton#activeTool[cursorMuted="true"] {
        background-color: #C6B699;
        border: 2px solid #757068;
        color: rgba(51, 51, 51, 185);
    }
    QPushButton#activeBg { background-color: #B5A07A; border: 2px solid #555555; }
    QPushButton#infoBtn {
        border-radius: 12px; font-size: 13px; font-weight: 700;
        font-family: Georgia, "Times New Roman", serif;
    }
    QToolTip {
        background-color: #333333; color: white;
        border: 1px solid #555; border-radius: 4px; padding: 4px; font-size: 12px;
    }
    QFrame#separator {
        background-color: #D6C3A1; max-height: 2px; min-height: 2px;
        border: none; margin: 4px 10px 4px 10px;
    }
    QMenu { background-color: #F5E8D5; color: #333333; border: 1px solid #D6C3A1; font-size: 14px; }
    QMenu::item { padding: 6px 20px; }
    QMenu::item:selected { background-color: #E6D5B8; }
"""


class CustomHoverMenu(FloatingPanel):
    def __init__(self, parent=None):
        super().__init__(None, parent)
        self.setStyleSheet(TOOLBAR_STYLESHEET)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.layout = QGridLayout(self)
        self.layout.setContentsMargins(15, 15, 15, 15)
        self.layout.setSpacing(8)

    def clear_actions(self):
        while self.layout.count():
            item = self.layout.takeAt(0)
            w = item.widget() if item else None
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def add_action(self, icon_or_text, tooltip, callback):
        btn = QPushButton()
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if isinstance(icon_or_text, str):
            btn.setText(icon_or_text)
        else:
            btn.setIcon(icon_or_text)
            btn.setIconSize(QSize(24, 24))
            
        btn.setFixedSize(36, 36)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMouseTracking(True)
        btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        btn.clicked.connect(callback)
        _install_fade_tooltip(btn, tooltip)
        
        idx = self.layout.count()
        self.layout.addWidget(btn, idx // 2, idx % 2)
        return btn

    def mousePressEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()

    def show_menu(self, anchor_widget):
        pos = FloatingPanel._smart_position(self, anchor_widget, prefer_left=True, gap=5)
        self.move(pos)
        if self.isVisible() and self._fade_state == 2:
            self.raise_()
        else:
            self.fade_in(150)
        _set_topmost_noactivate(self)

    def hide_menu(self):
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.hide_immediately()
        self.fade_out(120)

class ClickMenuButton(QPushButton):
    def __init__(self, icon, tooltip, parent=None):
        super().__init__(icon, parent)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.menu_widget = None
        self.clicked.connect(self._toggle_menu)

    def set_menu(self, menu_widget):
        self.menu_widget = menu_widget

    def _toggle_menu(self):
        if self.menu_widget:
            if self.menu_widget.isVisible() and self.menu_widget._fade_state in (1, 2):
                self.menu_widget.hide_menu()
            else:
                if hasattr(self.window(), 'shape_menu') and self.window().shape_menu != self.menu_widget and self.window().shape_menu.isVisible():
                    self.window().shape_menu.hide_menu()
                if hasattr(self.window(), 'main_coordinator') and self.window().main_coordinator:
                    palette = getattr(self.window().main_coordinator, 'color_palette', None)
                    if palette and palette.isVisible() and not getattr(palette, 'is_detached', False):
                        palette.fade_out()
                    help_win = getattr(self.window().main_coordinator, 'help_window', None)
                    if help_win and help_win._fade_state in (1, 2):
                        help_win.fade_out(120)
                self.menu_widget.show_menu(self)
                self.menu_widget.raise_()


class DragHandle(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 12)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._press_mouse_global = None
        self._press_parent_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._press_mouse_global = event.globalPosition().toPoint()
            self._press_parent_pos = self.parent().pos()
            if hasattr(self.parent(), 'signals') and self.parent().signals:
                if hasattr(self.parent().signals, 'dismiss_transient_flyouts'):
                    self.parent().signals.dismiss_transient_flyouts.emit()
            tip = FadeTooltip.active_instance()
            if tip is not None:
                tip.cancel()
            event.accept()

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_mouse_global is not None and self._press_parent_pos is not None:
            parent = self.parent()
            mouse_vector = event.globalPosition().toPoint() - self._press_mouse_global
            unconstrained_parent_pos = self._press_parent_pos + mouse_vector
            margin = 4

            if parent.__class__.__name__ == 'ToolbarWindow':
                # Pure Pill-Handle Bounding for main toolbar
                h_x, h_y = self.x(), self.y()
                h_w, h_h = self.width(), self.height()
                unconstrained_handle_rect = QRect(
                    unconstrained_parent_pos.x() + h_x,
                    unconstrained_parent_pos.y() + h_y,
                    h_w, h_h,
                )
                screen = (
                    QApplication.screenAt(unconstrained_handle_rect.center())
                    or QApplication.screenAt(event.globalPosition().toPoint())
                    or QApplication.primaryScreen()
                )
                avail = _safe_screen_rect(screen=screen, available=True)
                clamped_handle_x = max(
                    avail.left() + margin,
                    min(avail.right() - h_w - margin, unconstrained_handle_rect.left()),
                )
                clamped_handle_y = max(
                    avail.top() + margin,
                    min(avail.bottom() - h_h - margin, unconstrained_handle_rect.top()),
                )
                clamped_parent_pos = QPoint(clamped_handle_x - h_x, clamped_handle_y - h_y)
                old_pos = parent.pos()
                parent.move(clamped_parent_pos)
                parent.has_been_dragged = True
                actual_delta = clamped_parent_pos - old_pos
                if not actual_delta.isNull() and hasattr(parent, 'signals') and hasattr(parent.signals, 'toolbar_moved'):
                    parent.signals.toolbar_moved.emit(actual_delta)
            else:
                FloatingPanel._move_clamped_draggable(parent, unconstrained_parent_pos, margin=margin)
                parent.has_been_dragged = True
            event.accept()

    def mouseReleaseEvent(self, event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if event.button() == Qt.MouseButton.LeftButton or self._press_mouse_global is not None:
            self._press_mouse_global = None
            self._press_parent_pos = None
            parent = self.parent()
            if parent is not None:
                FloatingPanel._snap_or_detach_palette(parent)
                coord = getattr(parent, 'main_coordinator', None)
                if parent.__class__.__name__ == 'ToolbarWindow' and coord is not None:
                    coord._save_toolbar_position()
        event.accept()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor('#D6C3A1'))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(5, 3, 30, 6), 3, 3)


# ── Main Canvas Overlay ──

class TileCache:
    """Sparse 256x256 HiDPI QPixmap tile cache: zero idle RAM, O(dirty tiles) rebake & integer-px blit."""
    TILE_SIZE = 256

    def __init__(self):
        self.tiles = {}  # (tx, ty) -> QPixmap
        self.dpr = 1.0
        self.width = 0
        self.height = 0
        self._tile_w_log = float(self.TILE_SIZE)

    def resize(self, width, height, dpr):
        """Update dimensions/DPR. Returns True if DPR changed and a full rebake is required."""
        new_dpr = max(1.0, float(dpr))
        new_w = max(1, int(width))
        new_h = max(1, int(height))
        dpr_changed = abs(self.dpr - new_dpr) > 1e-4
        self.width = new_w
        self.height = new_h
        if dpr_changed:
            self.dpr = new_dpr
            phys_px = max(1, int(round(self.TILE_SIZE * new_dpr)))
            self._tile_w_log = phys_px / new_dpr
            self.tiles.clear()
            return True
        tw = self._tile_w_log
        max_tx = int(math.floor(max(0.0, new_w - 1e-4) / tw))
        max_ty = int(math.floor(max(0.0, new_h - 1e-4) / tw))
        stale = [k for k in self.tiles if k[0] > max_tx or k[1] > max_ty or k[0] < 0 or k[1] < 0]
        for k in stale:
            del self.tiles[k]
        return False

    def clear(self):
        self.tiles.clear()

    def _tile_range(self, rect):
        if rect is None or rect.isEmpty() or self.width <= 0 or self.height <= 0 or not _is_finite_rect(rect):
            return 0, -1, 0, -1
        tw = self._tile_w_log
        x0 = max(0, int(math.floor(rect.left() / tw)))
        x1 = min(int(math.floor(max(0.0, self.width - 1e-4) / tw)), int(math.floor(rect.right() / tw)))
        y0 = max(0, int(math.floor(rect.top() / tw)))
        y1 = min(int(math.floor(max(0.0, self.height - 1e-4) / tw)), int(math.floor(rect.bottom() / tw)))
        return x0, x1, y0, y1

    def tile_keys_for_rect(self, rect):
        x0, x1, y0, y1 = self._tile_range(rect)
        if x1 < x0 or y1 < y0:
            return []
        return [(tx, ty) for ty in range(y0, y1 + 1) for tx in range(x0, x1 + 1)]

    def _get_or_create_tile(self, key):
        pix = self.tiles.get(key)
        if pix is None:
            px = max(1, int(round(self.TILE_SIZE * self.dpr)))
            pix = QPixmap(px, px)
            pix.setDevicePixelRatio(self.dpr)
            pix.fill(Qt.GlobalColor.transparent)
            self.tiles[key] = pix
        return pix

    def bake_stroke(self, stroke, bounds, draw_fn):
        keys = self.tile_keys_for_rect(bounds)
        if not keys:
            return
        tw = self._tile_w_log
        clip = QRectF(0.0, 0.0, tw, tw)
        for tx, ty in keys:
            pix = self._get_or_create_tile((tx, ty))
            painter = QPainter(pix)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setClipRect(clip)
                painter.translate(-tx * tw, -ty * tw)
                draw_fn(
                    painter,
                    stroke['path'],
                    stroke['pen'],
                    stroke['mode'],
                    stroke.get('points'),
                    stroke.get('pressures'),
                )
            finally:
                if painter.isActive():
                    painter.end()

    def rebake_all(self, paths, exclude_set, bounds_fn, draw_fn):
        self.tiles.clear()
        if not paths:
            return
        buckets = {}
        for i, p in enumerate(paths):
            if i in exclude_set or p['mode'] == ToolMode.ERASER:
                continue
            for key in self.tile_keys_for_rect(bounds_fn(p)):
                bucket = buckets.get(key)
                if bucket is None:
                    buckets[key] = [p]
                else:
                    bucket.append(p)
        tw = self._tile_w_log
        clip = QRectF(0.0, 0.0, tw, tw)
        for (tx, ty), bucket in buckets.items():
            pix = self._get_or_create_tile((tx, ty))
            painter = QPainter(pix)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setClipRect(clip)
                painter.translate(-tx * tw, -ty * tw)
                for p in bucket:
                    draw_fn(painter, p['path'], p['pen'], p['mode'], p.get('points'), p.get('pressures'))
            finally:
                if painter.isActive():
                    painter.end()

    def rebake_rect(self, dirty_rect, candidate_indices, paths, exclude_set, bounds_fn, draw_fn):
        keys = self.tile_keys_for_rect(dirty_rect)
        if not keys:
            return
        tw = self._tile_w_log
        clip = QRectF(0.0, 0.0, tw, tw)
        buckets = {k: [] for k in keys}
        key_set = set(keys)
        for idx in sorted(candidate_indices):
            if idx in exclude_set or idx >= len(paths):
                continue
            p = paths[idx]
            if p['mode'] == ToolMode.ERASER:
                continue
            b = bounds_fn(p)
            for k in self.tile_keys_for_rect(b):
                if k in key_set:
                    buckets[k].append(p)
        for k, bucket in buckets.items():
            if not bucket:
                self.tiles.pop(k, None)
                continue
            tx, ty = k
            pix = self.tiles.get(k)
            if pix is None:
                pix = self._get_or_create_tile(k)
            else:
                pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setClipRect(clip)
                painter.translate(-tx * tw, -ty * tw)
                for p in bucket:
                    draw_fn(painter, p['path'], p['pen'], p['mode'], p.get('points'), p.get('pressures'))
            finally:
                if painter.isActive():
                    painter.end()

    def bake_from_live_buffer(self, bounds, live_buffer, opacity=1.0):
        """Blit finalized live stroke raster into intersecting 256x256 tiles in O(dirty tiles)."""
        if live_buffer is None:
            return
        keys = self.tile_keys_for_rect(bounds)
        if not keys:
            return
        tw = self._tile_w_log
        dpr = self.dpr
        buf_w = live_buffer.width()
        buf_h = live_buffer.height()
        for tx, ty in keys:
            pix = self._get_or_create_tile((tx, ty))
            px_w = pix.width()
            px_h = pix.height()
            src_x = tx * tw * dpr
            src_y = ty * tw * dpr
            src_rect = QRectF(src_x, src_y, float(px_w), float(px_h)).intersected(
                QRectF(0.0, 0.0, float(buf_w), float(buf_h))
            )
            if src_rect.isEmpty():
                continue
            dst_rect = QRectF(
                (src_rect.x() - src_x) / dpr,
                (src_rect.y() - src_y) / dpr,
                src_rect.width() / dpr,
                src_rect.height() / dpr,
            )
            painter = QPainter(pix)
            try:
                painter.setOpacity(opacity)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                painter.drawPixmap(dst_rect, live_buffer, src_rect)
            finally:
                if painter.isActive():
                    painter.end()

    def blit(self, painter, clip_rect):
        tw = self._tile_w_log
        x0, x1, y0, y1 = self._tile_range(clip_rect)
        if x1 < x0 or y1 < y0:
            return
        prev_smooth = bool(painter.renderHints() & QPainter.RenderHint.SmoothPixmapTransform)
        if prev_smooth:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        for ty in range(y0, y1 + 1):
            y = ty * tw
            for tx in range(x0, x1 + 1):
                pix = self.tiles.get((tx, ty))
                if pix is not None:
                    painter.drawPixmap(QPointF(tx * tw, y), pix)
        if prev_smooth:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)


class OverlayWindow(QMainWindow):
    MAX_UNDO_STEPS = 5000
    MAX_STROKES = 50000
    GRID_CELL = 128

    def __init__(self, signals):
        super().__init__()
        self.signals = signals

        # Tool and background state
        self.mode = ToolMode.PEN
        self._cursor_return_mode = ToolMode.PEN
        self.bg_mode = BackgroundMode.TRANSPARENT
        self.is_click_through = False
        self.ink_visible = True
        self.current_shape = ShapeType.LINE

        # Background color definitions & hardware-accelerated cross-fade animation
        self._bg_colors = {
            BackgroundMode.TRANSPARENT: QColor(0, 0, 0, 2),
            BackgroundMode.WHITEBOARD: QColor(255, 255, 255, 255),
            BackgroundMode.BLACKBOARD: QColor(34, 34, 34, 255)
        }
        self._current_bg_color = QColor(0, 0, 0, 2)
        self._bg_anim = QVariantAnimation(self)
        self._bg_anim.setDuration(220)
        self._bg_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._bg_anim.valueChanged.connect(self._on_bg_anim_step)
        self._bg_anim.finished.connect(self._on_bg_anim_finished)

        # Colors and sizes
        self.pen_color = QColor(COLORS[0])
        self.highlighter_color = QColor(COLORS[5])
        self.pen_size = 5
        self.highlighter_size = 25
        self.eraser_size = 40

        # Stroke data
        self._paths = []
        self._spatial_cells = {}
        self._spatial_dirty = False
        self._spatial_sig = (0, 0, None, None, None)
        self.current_path = None
        self.current_pen = None
        self.last_point = None
        self.raw_points = []
        self.raw_pressures = []         # Pressure value (0.0–1.0) per raw_point
        self._live_segs = []            # Incremental precomputed (p0, p1, width) segments during live stroke
        self._live_last_mid = None
        self._live_min_p = 1.0
        self._live_max_p = 1.0
        self._live_buf_is_uniform = True
        self._live_buffer = None
        self._live_buffer_valid = False
        self._live_dirty_rect = QRectF()
        self.drawing = False
        self.undo_history = []
        self.redo_history = []
        self._active_erase_snapshot = None
        self._active_erase_removed = []

        # Pen tablet support
        self._tablet_pressure = 1.0     # Current pressure (1.0 = full/mouse)
        self._tablet_active = False     # True while stylus is in contact
        self._pre_eraser_mode = None    # Tool mode before eraser-end auto-switch
        self._from_tablet_eraser = False
        self._stylus_button1_action = 'hold_eraser'
        self._stylus_button2_action = 'undo'
        self._tablet_slot_down = {1: False, 2: False}
        self._mouse_slot_down = {1: False, 2: False}
        self._active_barrel_hold = None
        self._pre_barrel_mode = None
        self._from_barrel_button = False
        self._pending_barrel_restore = False
        self._tablet_in_eraser = False
        self._barrel_toggle_prev = ToolMode.PEN
        self._mouse_barrel_drag_start = None
        self._mouse_barrel_dragging = False
        self._input_diag_callback = None
        self._cursor_cache = OrderedDict()

        # Select state
        self.selected_path_indices = []
        self.master_obb = None
        self.selection_start_master_obb = None
        self.is_lassoing = False
        self.lasso_path = None
        self._lasso_last_pos = None
        self.selection_action = None # None, 'drag', 'rotate', 'scale'
        self.selection_start_pos = None
        self.selection_start_path = None
        self.selection_start_center = None
        self.selection_rotation_start_angle = 0
        self.selection_start_states = []
        self.selection_resize_pending = False
        self.selection_scale_handle = 2
        self._selection_ink_span = None
        self._selection_raw_obb = None
        self._selection_drag_cache = None
        self._selection_drag_delta = QPointF()
        self._last_select_tablet_pos = None
        self.scale_stroke_width = False
        self.tablet_foreground_mode = False
        self._elevated_warned = False
        self._tablet_err_logged = False
        self._closing = False
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.setInterval(50)
        self._restore_timer.timeout.connect(self._restore_overlay_from_minimize)
        self.selection_additive = False
        self._prev_foreground_hwnd = None
        self._suppress_mode_signal = False
        self._wheel_size_accum = 0
        self._z_order_callback = None
        self._unexpected_close_callback = None
        self._panel_owner_callback = None
        self._has_been_shown = False
        self._hidden_by_visibility = False
        self._spatial_min_cx = 0
        self._spatial_max_cx = -1
        self._spatial_min_cy = 0
        self._spatial_max_cy = -1

        # Connect signals
        self.signals.switch_pen.connect(lambda: self._on_signal_switch_mode(ToolMode.PEN))
        self.signals.switch_highlighter.connect(lambda: self._on_signal_switch_mode(ToolMode.HIGHLIGHTER))
        self.signals.switch_eraser.connect(lambda: self._on_signal_switch_mode(ToolMode.ERASER))
        self.signals.switch_cursor.connect(lambda: self._on_signal_switch_mode(ToolMode.CURSOR))
        self.signals.toggle_cursor_mode.connect(self.toggle_cursor_mode)
        self.signals.switch_select.connect(lambda: self._on_signal_switch_mode(ToolMode.SELECT))
        self.signals.clear_screen.connect(self.clear_screen)
        self.signals.undo.connect(self.undo)
        self.signals.redo.connect(self.redo)
        self.signals.change_color.connect(self.set_color)
        self.signals.toggle_background.connect(self.toggle_background)
        self.signals.toggle_visibility.connect(self.toggle_visibility)
        self.signals.switch_shape.connect(self._on_signal_switch_shape)
        self.signals.change_pen_size.connect(self.set_pen_size)
        self.signals.change_highlighter_size.connect(self.set_highlighter_size)
        self.signals.change_eraser_size.connect(self.set_eraser_size)
        self.signals.increment_size.connect(lambda: self._step_size(1))
        self.signals.decrement_size.connect(lambda: self._step_size(-1))
        self.signals.toggle_scale_stroke_width.connect(self.set_scale_stroke_width)
        self.signals.toggle_tablet_foreground_mode.connect(self.set_tablet_foreground_mode)

        self.setWindowTitle("Pen 11")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setTabletTracking(True)

        # Single primary monitor geometry (multi-monitor spanning removed for simplicity & reliability)
        primary_rect = _safe_screen_rect(available=False)
        self.setGeometry(primary_rect)

        primary = QApplication.primaryScreen()
        self._connected_primary_screen = primary
        if primary is not None:
            primary.geometryChanged.connect(self._on_screens_changed)
        app_inst = QApplication.instance()
        if app_inst is not None:
            app_inst.primaryScreenChanged.connect(self._on_primary_screen_changed)

        # Two-layer sparse tile cache (0 MB idle allocation, O(dirty tiles) rebake)
        self.canvas_cache = TileCache()
        self._init_canvas_cache()

        # Disable tablet press-and-hold delay and flicks on the overlay window
        self._explicit_hide = False
        self.hotkey_mgr = None
        _sync_native_hwnd_props(self, ensure_created=True)

        self.set_mode(ToolMode.PEN)

    @property
    def paths(self):
        return self._paths

    @paths.setter
    def paths(self, value):
        self._paths = list(value) if value is not None else []
        self._invalidate_spatial_grid()

    def _on_primary_screen_changed(self, new_screen):
        old_screen = getattr(self, '_connected_primary_screen', None)
        if old_screen is not None and old_screen is not new_screen:
            try:
                old_screen.geometryChanged.disconnect(self._on_screens_changed)
            except Exception:
                pass
        self._connected_primary_screen = new_screen
        if new_screen is not None:
            try:
                new_screen.geometryChanged.disconnect(self._on_screens_changed)
            except Exception:
                pass
            new_screen.geometryChanged.connect(self._on_screens_changed)
        self._on_screens_changed()

    def _on_screens_changed(self, *args):
        """Handle primary monitor resolution or DPI changes cleanly."""
        primary_rect = _safe_screen_rect(available=False)
        old_geo = self.geometry()
        delta_x = old_geo.left() - primary_rect.left()
        delta_y = old_geo.top() - primary_rect.top()

        if old_geo == primary_rect and delta_x == 0 and delta_y == 0:
            self._init_canvas_cache()
            return

        if delta_x != 0 or delta_y != 0:
            self._release_live_buffer()
            transform = QTransform().translate(delta_x, delta_y)
            t_inv = QTransform().translate(-delta_x, -delta_y)
            seen_ids = set()
            seen_deltas = set()

            def _translate_stroke(s):
                if s is None:
                    return
                sid = id(s)
                if sid in seen_ids:
                    return
                seen_ids.add(sid)
                s['path'] = transform.map(s['path'])
                s['obb'] = transform.map(s['obb'])
                if 'hit_path' in s:
                    s['hit_path'] = None
                s['bounds'] = None
                if s.get('points'):
                    s['points'] = [transform.map(pt) for pt in s['points']]

            def _translate_state(st):
                if st is None:
                    return
                if 'path' in st:
                    st['path'] = transform.map(st['path'])
                if 'obb' in st:
                    st['obb'] = transform.map(st['obb'])
                if st.get('points'):
                    st['points'] = [transform.map(pt) for pt in st['points']]

            for s in getattr(self, '_paths', ()):
                _translate_stroke(s)
            for action in list(getattr(self, 'undo_history', ())) + list(getattr(self, 'redo_history', ())):
                atype = action.get('type')
                if atype == 'add':
                    for item in action.get('strokes', ()):
                        _translate_stroke(item[1] if isinstance(item, tuple) else item)
                elif atype == 'delete':
                    for _idx, s in action.get('strokes', ()):
                        _translate_stroke(s)
                elif atype == 'clear':
                    for s in action.get('strokes', ()):
                        _translate_stroke(s)
                elif atype == 'transform':
                    if 'deltas' in action:
                        for d in action['deltas']:
                            _translate_stroke(d.get('object'))
                            did = id(d)
                            if did not in seen_deltas:
                                seen_deltas.add(did)
                                d['forward'] = t_inv * d['forward'] * transform
                                d['inverse'] = t_inv * d['inverse'] * transform
                    for st in action.get('states', ()):
                        _translate_stroke(st.get('object'))
                        _translate_state(st.get('before'))
                        _translate_state(st.get('after'))
                elif atype == 'recolor':
                    for item in action.get('items', ()):
                        _translate_stroke(item.get('object'))
            if getattr(self, 'master_obb', None) is not None:
                self.master_obb = transform.map(self.master_obb)
            if getattr(self, 'lasso_path', None) is not None:
                self.lasso_path = transform.map(self.lasso_path)
            self._invalidate_spatial_grid()
            self.canvas_cache.clear()

        self.setGeometry(primary_rect)
        self._init_canvas_cache()
        if (delta_x != 0 or delta_y != 0) and getattr(self, 'paths', None) and self.ink_visible:
            self._rebake_cache(exclude_indices=getattr(self, 'selected_path_indices', None))
        self._update_scene()

    def _update_scene(self, scene_rect=None):
        """Schedule repaint on OverlayWindow."""
        if scene_rect is None:
            self.update()
        else:
            self.update(scene_rect)

    def _on_signal_switch_mode(self, new_mode):
        if not getattr(self, '_suppress_mode_signal', False):
            self.set_mode(new_mode)

    def _on_signal_switch_shape(self, shape_type):
        self.current_shape = shape_type
        if not getattr(self, '_suppress_mode_signal', False):
            self.set_mode(ToolMode.SHAPE)

    def _emit_mode_sync_signal(self, target_mode):
        """Sync Toolbar/Coordinator UI for target_mode without re-entering set_mode()."""
        signal_by_mode = {
            ToolMode.PEN: self.signals.switch_pen,
            ToolMode.HIGHLIGHTER: self.signals.switch_highlighter,
            ToolMode.ERASER: self.signals.switch_eraser,
            ToolMode.CURSOR: self.signals.switch_cursor,
            ToolMode.SELECT: self.signals.switch_select,
            ToolMode.SHAPE: self.signals.switch_shape,
        }
        signal = signal_by_mode.get(target_mode)
        if signal is None:
            return
        self._suppress_mode_signal = True
        try:
            if target_mode == ToolMode.SHAPE:
                signal.emit(self.current_shape)
            else:
                signal.emit()
        finally:
            self._suppress_mode_signal = False

    def _capture_external_foreground(self):
        """Remember the active non-Pen-11 window so SELECT mode can hand focus right back."""
        if sys.platform != "win32":
            return
        try:
            fg = _user32.GetForegroundWindow()
            if fg and _user32.IsWindow(fg):
                pid = wintypes.DWORD(0)
                _user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                if pid.value != os.getpid():
                    self._prev_foreground_hwnd = int(fg)
        except Exception:
            pass

    def _enable_select_focus(self):
        """Allow keyboard focus strictly during active SELECT mode or Tablet Profile Mode."""
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _apply_win32_exstyle(self, remove_flags=WS_EX_NOACTIVATE)
        self.setFocus()
        if callable(getattr(self, '_z_order_callback', None)):
            QTimer.singleShot(0, self._z_order_callback)

    def _should_preserve_tablet_foreground(self):
        """Return True when Tablet Profile Mode should keep overlay activatable."""
        return bool(self.tablet_foreground_mode and self.ink_visible and self.mode != ToolMode.CURSOR)

    def _activate_for_tablet_profile(self):
        """Make overlay activatable and request foreground so tablet drivers match Pen 11.exe."""
        if not self._should_preserve_tablet_foreground():
            return
        self._capture_external_foreground()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _apply_win32_exstyle(self, remove_flags=WS_EX_NOACTIVATE)
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen" and self.isVisible():
            hwnd = _valid_hwnd(self)
            if hwnd:
                try:
                    ok = bool(_user32.SetForegroundWindow(hwnd))
                    if not ok:
                        _logger.debug(
                            "SetForegroundWindow(%s) denied (fg=%s)",
                            hwnd,
                            _user32.GetForegroundWindow(),
                        )
                except Exception as exc:
                    _logger.debug("SetForegroundWindow(%s) error: %s", hwnd, exc)
            self.activateWindow()
        if callable(getattr(self, '_z_order_callback', None)):
            QTimer.singleShot(0, self._z_order_callback)

    def _restore_noactivate_if_needed(self):
        if not self._should_preserve_tablet_foreground():
            self._restore_foreground_and_noactivate()

    def _restore_foreground_and_noactivate(self):
        """Re-apply non-activating Win32 style and return keyboard focus to the previous app."""
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if self.hasFocus():
            self.clearFocus()
        _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE)
        if sys.platform == "win32":
            prev_hwnd = getattr(self, '_prev_foreground_hwnd', None)
            self._prev_foreground_hwnd = None
            my_hwnd = _valid_hwnd(self)
            try:
                fg = _user32.GetForegroundWindow()
                fg_int = int(fg) if fg else 0
                pid = wintypes.DWORD(0)
                if fg_int:
                    _user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                if (
                    prev_hwnd
                    and ((my_hwnd and fg_int == my_hwnd) or pid.value == os.getpid())
                    and _user32.IsWindow(prev_hwnd)
                    and _user32.IsWindowVisible(prev_hwnd)
                ):
                    _user32.SetForegroundWindow(prev_hwnd)
            except Exception:
                pass
        if callable(getattr(self, '_z_order_callback', None)):
            self._z_order_callback()
        elif not self.is_click_through:
            _set_topmost_noactivate(self)

    def _handle_activation_native_event(self, event_type, message, target_widget=None):
        """Allow activation strictly in SELECT mode (click/pointer) or Tablet Profile Mode while drawing."""
        if message and event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message in (WM_MOUSEACTIVATE, WM_POINTERACTIVATE):
                trigger_msg = (int(msg.lParam) >> 16) & 0xFFFF
                is_activate_btn = (
                    msg.message == WM_POINTERACTIVATE
                    or trigger_msg in (WM_LBUTTONDOWN, WM_POINTERDOWN)
                    or (
                        self.tablet_foreground_mode
                        and self.mode != ToolMode.CURSOR
                        and trigger_msg in (WM_RBUTTONDOWN, WM_MBUTTONDOWN, WM_XBUTTONDOWN)
                    )
                )
                allow_activate = (
                    self.ink_visible
                    and not self.is_click_through
                    and is_activate_btn
                    and (
                        self.mode == ToolMode.SELECT
                        or (self.tablet_foreground_mode and self.mode != ToolMode.CURSOR)
                    )
                )
                target = target_widget or self
                if allow_activate:
                    self._capture_external_foreground()
                    target.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                    hwnd = _valid_hwnd(target)
                    if hwnd:
                        _apply_win32_exstyle(target, remove_flags=WS_EX_NOACTIVATE)
                    if callable(getattr(self, '_z_order_callback', None)):
                        QTimer.singleShot(0, self._z_order_callback)
                    return True, (PA_ACTIVATE if msg.message == WM_POINTERACTIVATE else MA_ACTIVATE)
                return True, (PA_NOACTIVATE if msg.message == WM_POINTERACTIVATE else MA_NOACTIVATE)
        return False, 0

    def nativeEvent(self, event_type, message):
        return self._handle_activation_native_event(event_type, message, target_widget=self)

    # ── Spatial Hash Grid (128x128) & Capsule Hit-Testing ──

    def _stroke_bounds(self, stroke):
        b = stroke.get('bounds')
        if b is not None and not b.isEmpty():
            return b
        rect = stroke['path'].boundingRect()
        raw_pts = stroke.get('points')
        if raw_pts:
            xs = [p.x() for p in raw_pts]
            ys = [p.y() for p in raw_pts]
            pts_rect = QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
            rect = pts_rect if rect.isNull() else rect.united(pts_rect)
        margin = max(2.0, stroke['pen'].widthF() * 0.5 + 2.0)
        b = rect.adjusted(-margin, -margin, margin, margin)
        stroke['bounds'] = b
        return b

    def _invalidate_spatial_grid(self):
        self._spatial_dirty = True
        self._spatial_base_offset = 0
        self._spatial_cells.clear()
        self._spatial_sig = (0, 0, None, None, None)

    def _compute_spatial_sig(self):
        p = self._paths
        n = len(p)
        return (n, id(p), id(p[0]), id(p[n >> 1]), id(p[-1])) if n else (0, 0, None, None, None)

    def _spatial_cell_bounds(self, rect):
        """Return defensive clamped (x0, x1, y0, y1) spatial grid cell bounds for rect, or None if invalid."""
        if rect is None or rect.isNull():
            return None
        left, right, top, bottom = rect.left(), rect.right(), rect.top(), rect.bottom()
        if not (math.isfinite(left) and math.isfinite(right) and math.isfinite(top) and math.isfinite(bottom)):
            return None
        pad = 4096.0
        min_x = -pad
        min_y = -pad
        max_x = max(float(self.width()), 8192.0) + pad
        max_y = max(float(self.height()), 8192.0) + pad
        cs = self.GRID_CELL
        return (
            int(math.floor(max(min_x, min(max_x, left)) / cs)),
            int(math.floor(max(min_x, min(max_x, right)) / cs)),
            int(math.floor(max(min_y, min(max_y, top)) / cs)),
            int(math.floor(max(min_y, min(max_y, bottom)) / cs)),
        )

    def _spatial_evict_front(self, evicted_bounds):
        """O(1) update after paths.pop(0) using _spatial_base_offset so MAX_STROKES avoids full 50k rebuild."""
        if self._spatial_dirty or not self._spatial_cells:
            self._invalidate_spatial_grid()
            return
        old_sid = getattr(self, '_spatial_base_offset', 0)
        self._spatial_base_offset = old_sid + 1
        cell_range = self._spatial_cell_bounds(evicted_bounds)
        if cell_range is not None:
            x0, x1, y0, y1 = cell_range
            cells = self._spatial_cells
            for cy in range(y0, y1 + 1):
                for cx in range(x0, x1 + 1):
                    key = (cx, cy)
                    bucket = cells.get(key)
                    if bucket:
                        if bucket[0] == old_sid:
                            bucket.pop(0)
                        elif old_sid in bucket:
                            bucket.remove(old_sid)
                        if not bucket:
                            cells.pop(key, None)
        self._spatial_sig = self._compute_spatial_sig()

    def _spatial_add_index(self, idx, bounds):
        if self._spatial_dirty:
            return
        cell_range = self._spatial_cell_bounds(bounds)
        if cell_range is None:
            return
        x0, x1, y0, y1 = cell_range
        if self._spatial_max_cx < self._spatial_min_cx:
            self._spatial_min_cx, self._spatial_max_cx = x0, x1
            self._spatial_min_cy, self._spatial_max_cy = y0, y1
        else:
            self._spatial_min_cx = min(self._spatial_min_cx, x0)
            self._spatial_max_cx = max(self._spatial_max_cx, x1)
            self._spatial_min_cy = min(self._spatial_min_cy, y0)
            self._spatial_max_cy = max(self._spatial_max_cy, y1)
        sid = idx + getattr(self, '_spatial_base_offset', 0)
        cells = self._spatial_cells
        for cy in range(y0, y1 + 1):
            for cx in range(x0, x1 + 1):
                key = (cx, cy)
                bucket = cells.get(key)
                if bucket is None:
                    cells[key] = [sid]
                else:
                    bucket.append(sid)
        self._spatial_sig = self._compute_spatial_sig()

    def _rebuild_spatial_grid(self):
        cells = {}
        min_cx = min_cy = 10**9
        max_cx = max_cy = -(10**9)
        for idx, s in enumerate(self._paths):
            cell_range = self._spatial_cell_bounds(self._stroke_bounds(s))
            if cell_range is None:
                continue
            x0, x1, y0, y1 = cell_range
            if x0 < min_cx:
                min_cx = x0
            if x1 > max_cx:
                max_cx = x1
            if y0 < min_cy:
                min_cy = y0
            if y1 > max_cy:
                max_cy = y1
            for cy in range(y0, y1 + 1):
                for cx in range(x0, x1 + 1):
                    key = (cx, cy)
                    bucket = cells.get(key)
                    if bucket is None:
                        cells[key] = [idx]
                    else:
                        bucket.append(idx)
        self._spatial_base_offset = 0
        self._spatial_cells = cells
        self._spatial_min_cx = min_cx if cells else 0
        self._spatial_max_cx = max_cx if cells else -1
        self._spatial_min_cy = min_cy if cells else 0
        self._spatial_max_cy = max_cy if cells else -1
        self._spatial_dirty = False
        self._spatial_sig = self._compute_spatial_sig()

    def _query_spatial_rect(self, rect):
        n = len(self._paths)
        if n == 0 or not _is_finite_rect(rect):
            return set()
        sig = self._compute_spatial_sig()
        if self._spatial_dirty or sig != self._spatial_sig:
            self._rebuild_spatial_grid()
        if not self._spatial_cells:
            return set()
        cell_range = self._spatial_cell_bounds(rect)
        if cell_range is None:
            return set()
        x0, x1, y0, y1 = cell_range
        min_cx = getattr(self, '_spatial_min_cx', x0)
        max_cx = getattr(self, '_spatial_max_cx', x1)
        min_cy = getattr(self, '_spatial_min_cy', y0)
        max_cy = getattr(self, '_spatial_max_cy', y1)
        x0 = max(x0, min_cx)
        x1 = min(x1, max_cx)
        y0 = max(y0, min_cy)
        y1 = min(y1, max_cy)
        if x1 < x0 or y1 < y0:
            return set()
        out = set()
        cells = self._spatial_cells
        if (x1 - x0 + 1) * (y1 - y0 + 1) > len(cells):
            for (cx, cy), bucket in cells.items():
                if x0 <= cx <= x1 and y0 <= cy <= y1:
                    out.update(bucket)
        else:
            for cy in range(y0, y1 + 1):
                for cx in range(x0, x1 + 1):
                    bucket = cells.get((cx, cy))
                    if bucket:
                        out.update(bucket)
        base = getattr(self, '_spatial_base_offset', 0)
        if base:
            return {sid - base for sid in out if base <= sid < base + n}
        return out

    def _query_spatial_point(self, pt, radius):
        r = max(2.0, float(radius))
        return self._query_spatial_rect(QRectF(pt.x() - r, pt.y() - r, r * 2.0, r * 2.0))

    @staticmethod
    def _eval_curve_polyline(pts):
        """Approximate quadratic-midpoint curve polyline (adaptive on fast corners, zero stroker bloat)."""
        n = len(pts)
        if n <= 2:
            return pts
        out = [pts[0]]

        def _append_quad(s_pt, c_pt, e_pt):
            leg1 = math.hypot(c_pt.x() - s_pt.x(), c_pt.y() - s_pt.y())
            leg2 = math.hypot(e_pt.x() - c_pt.x(), e_pt.y() - c_pt.y())
            poly_len = leg1 + leg2
            if poly_len <= 24.0:
                out.append((s_pt * 0.25) + (c_pt * 0.5) + (e_pt * 0.25))
                out.append(e_pt)
                return
            steps = min(8, max(2, int(math.ceil(poly_len / 16.0))))
            inv = 1.0 / steps
            for step in range(1, steps + 1):
                t = step * inv
                om = 1.0 - t
                out.append(QPointF(
                    om * om * s_pt.x() + 2.0 * om * t * c_pt.x() + t * t * e_pt.x(),
                    om * om * s_pt.y() + 2.0 * om * t * c_pt.y() + t * t * e_pt.y(),
                ))

        m_prev = (pts[0] + pts[1]) * 0.5
        _append_quad(pts[0], pts[0], m_prev)
        for k in range(1, n - 2):
            m_next = (pts[k] + pts[k + 1]) * 0.5
            _append_quad(m_prev, pts[k], m_next)
            m_prev = m_next
        _append_quad(m_prev, pts[n - 2], pts[n - 1])
        return out

    def _selection_dirty_rect(self, extra_indices=None):
        """Return safe union of selection OBB+handles AND full _stroke_bounds (supports up to 200px scaled strokes)."""
        dirty = self.master_obb.boundingRect().adjusted(-64.0, -64.0, 64.0, 64.0) if self.master_obb else QRectF()
        drag_cache = getattr(self, '_selection_drag_cache', None)
        if self.selection_action == 'drag' and drag_cache is not None and not extra_indices:
            delta = getattr(self, '_selection_drag_delta', QPointF())
            dirty = dirty.united(drag_cache[2].translated(delta).adjusted(-64.0, -64.0, 64.0, 64.0))
            return dirty
        indices = set(self.selected_path_indices)
        if extra_indices:
            indices.update(extra_indices)
        for idx in indices:
            if 0 <= idx < len(self._paths):
                dirty = dirty.united(self._stroke_bounds(self._paths[idx]))
        return dirty

    def _prepare_selection_drag_cache(self):
        """Rasterize selected strokes once to a HiDPI pixmap so multi-stroke drag runs at 1 blit/frame."""
        self._selection_drag_cache = None
        self._selection_drag_delta = QPointF()
        indices = getattr(self, 'selected_path_indices', None)
        if not indices or len(indices) > 5000:
            return
        bounds = QRectF()
        for idx in indices:
            if 0 <= idx < len(self._paths):
                bounds = bounds.united(self._stroke_bounds(self._paths[idx]))
        if bounds.isEmpty() or not _is_finite_rect(bounds):
            return
        ox = math.floor(bounds.left())
        oy = math.floor(bounds.top())
        w_log = max(1, int(math.ceil(bounds.right())) - ox)
        h_log = max(1, int(math.ceil(bounds.bottom())) - oy)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        pw = max(1, int(round(w_log * dpr)))
        ph = max(1, int(round(h_log * dpr)))
        if pw > 4096 or ph > 4096 or (pw * ph) > 16777216:
            return
        pm = QPixmap(pw, ph)
        if pm.isNull():
            return
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        try:
            if not p.isActive():
                return
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate(-float(ox), -float(oy))
            for idx in indices:
                if 0 <= idx < len(self._paths):
                    st = self._paths[idx]
                    self._draw_stroke(p, st['path'], st['pen'], st['mode'],
                                      st.get('points'), st.get('pressures'))
        finally:
            if p.isActive():
                p.end()
        origin_pt = QPointF(float(ox), float(oy))
        self._selection_drag_cache = (pm, origin_pt, QRectF(float(ox), float(oy), float(w_log), float(h_log)))

    def _apply_selection_drag_delta(self):
        """Commit deferred translation transform to underlying vector paths once when drag finishes."""
        cache = getattr(self, '_selection_drag_cache', None)
        transform = getattr(self, '_selection_active_transform', None)
        if cache is not None and transform is not None and not transform.isIdentity():
            for state in self.selection_start_states:
                idx = state['index']
                if 0 <= idx < len(self.paths):
                    stroke = self.paths[idx]
                    stroke['path'] = transform.map(state['path'])
                    stroke['obb'] = transform.map(state['obb'])
                    stroke['bounds'] = None
                    if 'hit_path' in stroke:
                        stroke['hit_path'] = None
                    if state.get('points') is not None:
                        stroke['points'] = [transform.map(pt) for pt in state['points']]
        self._selection_drag_cache = None
        self._selection_drag_delta = QPointF()

    @staticmethod
    def _stroke_hit_test(stroke, pos, hit_radius):
        """Exact analytical capsule hit-test along rendered curve; lazy outline test for geometric shapes."""
        bounds = stroke.get('bounds')
        if bounds is not None and not bounds.adjusted(-hit_radius, -hit_radius, hit_radius, hit_radius).contains(pos):
            return False
        pen_half = stroke['pen'].widthF() * 0.5
        thresh = pen_half + hit_radius
        thresh_sq = thresh * thresh
        px, py = pos.x(), pos.y()

        raw_pts = stroke.get('points')
        if raw_pts:
            pts = OverlayWindow._eval_curve_polyline(raw_pts)
            n = len(pts)
            if n == 1:
                dx = px - pts[0].x()
                dy = py - pts[0].y()
                return (dx * dx + dy * dy) <= thresh_sq
            prev = pts[0]
            x0, y0 = prev.x(), prev.y()
            for k in range(1, n):
                cur = pts[k]
                x1, y1 = cur.x(), cur.y()
                min_x = (x0 if x0 < x1 else x1) - thresh
                max_x = (x0 if x0 > x1 else x1) + thresh
                if min_x <= px <= max_x:
                    min_y = (y0 if y0 < y1 else y1) - thresh
                    max_y = (y0 if y0 > y1 else y1) + thresh
                    if min_y <= py <= max_y:
                        vx = x1 - x0
                        vy = y1 - y0
                        len_sq = vx * vx + vy * vy
                        if len_sq <= 1e-9:
                            dx = px - x0
                            dy = py - y0
                        else:
                            t = ((px - x0) * vx + (py - y0) * vy) / len_sq
                            if t < 0.0:
                                t = 0.0
                            elif t > 1.0:
                                t = 1.0
                            dx = px - (x0 + t * vx)
                            dy = py - (y0 + t * vy)
                        if (dx * dx + dy * dy) <= thresh_sq:
                            return True
                x0, y0 = x1, y1
            return False

        # Fallback for closed/multi-subpath geometric shapes: outline-only hit-test so hollow interiors stay click-through
        p = stroke['path']
        stroker = QPainterPathStroker()
        stroker.setWidth(max(12.0, stroke['pen'].widthF() + hit_radius * 2.0))
        stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return stroker.createStroke(p).contains(pos)

    def _sync_scoped_hotkeys(self):
        """Synchronize Win32 hotkeys with active tool mode and canvas visibility."""
        if hasattr(self, 'hotkey_mgr') and self.hotkey_mgr:
            if hasattr(self.hotkey_mgr, 'set_ink_visible'):
                self.hotkey_mgr.set_ink_visible(bool(self.ink_visible))
            scoped = bool(self.ink_visible and self.mode != ToolMode.CURSOR)
            self.hotkey_mgr.set_scoped_enabled(scoped)

    # ── GC safety (no-op fast path: O(1) incremental live segments avoid stop-the-world pauses) ──

    def _gc_watchdog_fire(self):
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self._reset_barrel_latches()
        self._restore_barrel_and_eraser_modes()

    def _gc_safe_disable(self):
        pass

    def _gc_safe_enable(self):
        pass

    # ── Size adjustments ──

    def _step_size(self, delta):
        limits = {
            ToolMode.PEN: (self.pen_size, self.set_pen_size, 1, 1, 30),
            ToolMode.SHAPE: (self.pen_size, self.set_pen_size, 1, 1, 30),
            ToolMode.HIGHLIGHTER: (self.highlighter_size, self.set_highlighter_size, 5, 5, 80),
            ToolMode.ERASER: (self.eraser_size, self.set_eraser_size, 10, 10, 100),
        }
        if self.mode in limits:
            curr, setter, step, min_v, max_v = limits[self.mode]
            setter(max(min_v, min(max_v, curr + delta * step)))

    def _cancel_selection_interaction(self):
        restored = False
        had_drag_cache = (
            self.selection_action == 'drag'
            and getattr(self, '_selection_drag_cache', None) is not None
        )
        if self.selection_action in ('drag', 'rotate', 'scale') and not had_drag_cache:
            for state in self.selection_start_states:
                idx = state['index']
                if idx >= len(self.paths):
                    continue
                stroke = self.paths[idx]
                stroke['path'] = QPainterPath(state['path'])
                stroke['obb'] = QPolygonF(state['obb'])
                stroke['bounds'] = None
                if 'hit_path' in stroke:
                    stroke['hit_path'] = None
                if state.get('points') is not None:
                    stroke['points'] = [QPointF(pt) for pt in state['points']]
                if 'pen_width' in state:
                    if 'raw_unclamped_width' in state:
                        self._restore_stroke_width_state(stroke, state['pen_width'], state['raw_unclamped_width'])
                    else:
                        stroke['pen'].setWidthF(state['pen_width'])
                restored = True

        self._selection_drag_cache = None
        self._selection_drag_delta = QPointF()
        self._last_select_tablet_pos = None
        self._selection_start_raw_obb = None
        self.selection_action = None
        self.selection_start_states.clear()
        self.selection_start_master_obb = None
        self._selection_active_transform = None
        self.selection_resize_pending = False
        self.selection_scale_handle = 2
        self._selection_ink_span = None
        self.is_lassoing = False
        self.lasso_path = None
        self._lasso_last_pos = None
        if restored:
            self._invalidate_spatial_grid()
        self._recalculate_master_obb()
        self._update_scene()

    @staticmethod
    def _restore_stroke_width_state(stroke, width, raw_unclamped=None):
        stroke['pen'].setWidthF(width)
        if raw_unclamped is None:
            stroke.pop('unclamped_width', None)
        else:
            stroke['unclamped_width'] = raw_unclamped

    def set_scale_stroke_width(self, enabled):
        self.scale_stroke_width = bool(enabled)

    def set_tablet_foreground_mode(self, enabled, activate=True):
        self.tablet_foreground_mode = bool(enabled)
        if not self.tablet_foreground_mode and (self.mode != ToolMode.SELECT or not self.selected_path_indices):
            if activate:
                self._restore_foreground_and_noactivate()
            else:
                self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE)
        elif self.tablet_foreground_mode and self.ink_visible and self.mode != ToolMode.CURSOR:
            if activate:
                self._activate_for_tablet_profile()
            else:
                self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                _apply_win32_exstyle(self, remove_flags=WS_EX_NOACTIVATE)

    def set_stylus_button_actions(self, btn1_action, btn2_action):
        """Configure in-process actions for stylus barrel Button 1 and Button 2."""
        a1 = btn1_action.strip().lower() if isinstance(btn1_action, str) else 'hold_eraser'
        a2 = btn2_action.strip().lower() if isinstance(btn2_action, str) else 'undo'
        self._stylus_button1_action = a1 if a1 in VALID_STYLUS_BARREL_ACTIONS else 'hold_eraser'
        self._stylus_button2_action = a2 if a2 in VALID_STYLUS_BARREL_ACTIONS else 'undo'
        held = getattr(self, '_active_barrel_hold', None)
        if held in (1, 2):
            active_action = self._stylus_button1_action if held == 1 else self._stylus_button2_action
            if self._BARREL_HOLD_MODES.get(active_action) != self.mode:
                if self._is_busy_interacting():
                    self._pending_barrel_restore = True
                else:
                    self._restore_barrel_hold_mode()

    def set_pen_size(self, size):
        self.pen_size = max(1, min(30, int(size)))
        label = "Shape" if self.mode == ToolMode.SHAPE else "Pen"
        self.signals.size_changed.emit(label, self.pen_size)
        if self.mode == ToolMode.PEN:
            self._update_cursor()

    def set_highlighter_size(self, size):
        self.highlighter_size = max(5, min(80, int(size)))
        self.signals.size_changed.emit("Highlighter", self.highlighter_size)
        if self.mode == ToolMode.HIGHLIGHTER:
            self._update_cursor()

    def set_eraser_size(self, size):
        self.eraser_size = max(10, min(100, int(size)))
        self.signals.size_changed.emit("Eraser", self.eraser_size)
        if self.mode == ToolMode.ERASER:
            self._update_cursor()

    # ── Cursor rendering ──

    def _set_scene_cursor(self, cursor):
        self.setCursor(cursor)

    def _update_cursor(self):
        if self.is_click_through or self.mode == ToolMode.CURSOR:
            self._set_scene_cursor(Qt.CursorShape.ArrowCursor)
            return
        if self.mode == ToolMode.SHAPE:
            self._set_scene_cursor(Qt.CursorShape.CrossCursor)
            return
        if self.mode == ToolMode.SELECT:
            self._set_scene_cursor(Qt.CursorShape.ArrowCursor)
            return

        dpr = max(1.0, float(self.devicePixelRatioF()))
        color_key = self.pen_color.name(QColor.NameFormat.HexArgb) if self.mode == ToolMode.PEN else (
            self.highlighter_color.name(QColor.NameFormat.HexArgb) if self.mode == ToolMode.HIGHLIGHTER else ''
        )
        size_key = self.pen_size if self.mode == ToolMode.PEN else (
            self.highlighter_size if self.mode == ToolMode.HIGHLIGHTER else self.eraser_size
        )
        cache_key = (self.mode, size_key, color_key, round(dpr, 2))
        cached_cursor = self._cursor_cache.get(cache_key)
        if cached_cursor is not None:
            self._cursor_cache.move_to_end(cache_key)
            self._set_scene_cursor(cached_cursor)
            return

        max_hw_log = max(18, int(64 // max(1.0, dpr)))
        if self.mode == ToolMode.ERASER:
            radius = max(5.0, self.eraser_size / 2.0)
            vis_radius = min(radius, max(5.0, (max_hw_log - 4) * 0.5))
            pad = min(int(math.ceil(vis_radius + 2.0)), max_hw_log // 2)
            w_log = h_log = pad * 2
            hx = hy = pad
            show_emoji = False
            emoji_pt = 9
        else:
            half = (
                max(2.0, self.pen_size / 2.0)
                if self.mode == ToolMode.PEN
                else max(4.0, float(self.highlighter_size)) * 0.5
            )
            if max_hw_log < 26:
                show_emoji = False
                emoji_pt = 7
                vis_half = min(half, max(2.0, (max_hw_log - 4) * 0.5))
                pad = min(int(math.ceil(vis_half + 2.0)), max_hw_log // 2)
                w_log = h_log = pad * 2
                hx = hy = pad
            else:
                show_emoji = True
                emoji_pt = 9 if max_hw_log >= 34 else 7
                e_right = 18 if emoji_pt == 9 else 15
                e_top = 16 if emoji_pt == 9 else 14
                max_vis_half = max(2.0, (max_hw_log - 3 - e_right) * 0.5)
                vis_half = min(half, max_vis_half)
                left = bottom = int(math.ceil(vis_half + 2.0))
                right = int(math.ceil(vis_half + e_right))
                top = int(math.ceil(vis_half + e_top))
                w_log = min(max_hw_log, left + right)
                h_log = min(max_hw_log, top + bottom)
                hx = left
                hy = max(top, h_log - bottom)

        px_w = min(64, max(1, int(math.ceil(w_log * dpr))))
        px_h = min(64, max(1, int(math.ceil(h_log * dpr))))
        pixmap = QPixmap(px_w, px_h)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if self.mode == ToolMode.PEN:
            radius = min(max(2.0, self.pen_size / 2.0), vis_half)
            painter.setBrush(self.pen_color)
            painter.setPen(QPen(QColor("black"), 1))
            painter.drawEllipse(QPointF(hx, hy), radius, radius)
            if show_emoji:
                painter.setFont(QFont("Segoe UI Emoji", emoji_pt))
                painter.drawText(int(hx + radius + 1), int(hy - radius - 1), "🖊️")

        elif self.mode == ToolMode.HIGHLIGHTER:
            w = min(max(4.0, float(self.highlighter_size)), vis_half * 2.0)
            rect = QRectF(hx - w / 2, hy - w / 2, w, w)
            color = QColor(self.highlighter_color)
            color.setAlpha(200)
            painter.setBrush(color)
            painter.setPen(QPen(QColor("black"), 1))
            painter.drawRoundedRect(rect, 4.0, 4.0)
            if show_emoji:
                painter.setFont(QFont("Segoe UI Emoji", emoji_pt))
                painter.drawText(int(hx + w / 2 + 1), int(hy - w / 2 - 1), "🖍️")

        elif self.mode == ToolMode.ERASER:
            radius = vis_radius
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 0, 0, 150), 2))
            painter.drawEllipse(QPointF(hx, hy), radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255, 150), 1))
            painter.drawEllipse(QPointF(hx, hy), radius - 1, radius - 1)

        painter.end()
        cursor = QCursor(pixmap, hx, hy)
        if len(self._cursor_cache) >= 32:
            self._cursor_cache.popitem(last=False)
        self._cursor_cache[cache_key] = cursor
        self._set_scene_cursor(cursor)

    # ── Mode / state ──

    def _warn_if_foreground_elevated(self):
        if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if self._elevated_warned or _is_process_elevated():
            return
        try:
            fg = _user32.GetForegroundWindow()
            if fg and _is_hwnd_elevated(fg):
                self._elevated_warned = True
                _logger.warning("Foreground window is elevated (UIPI); non-elevated Pen 11 cannot draw over admin apps.")
                tray = getattr(getattr(self, 'hotkey_mgr', None), 'coordinator', None)
                tray_icon = getattr(tray, 'tray', None) if tray else None
                if tray_icon and tray_icon.isVisible():
                    tray_icon.showMessage(
                        "Pen 11 — Admin Window Detected",
                        "The active app runs as Administrator. Windows UIPI blocks non-elevated overlays from drawing over it.",
                        QSystemTrayIcon.MessageIcon.Information,
                        4500,
                    )
        except Exception:
            pass

    def set_mode(self, new_mode):
        if new_mode == ToolMode.CURSOR and self.mode != ToolMode.CURSOR:
            self._cursor_return_mode = self.mode
        if self.mode == ToolMode.ERASER:
            self._finish_erase_action()
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        if new_mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER) and self.ink_visible:
            self._clear_live_buffer()
            self._live_buffer_valid = False
        else:
            self._release_live_buffer()
        self.current_path = None
        self.current_pen = None
        self._wheel_size_accum = 0
        if not getattr(self, '_from_tablet_eraser', False):
            self._pre_eraser_mode = None
            if not getattr(self, '_from_barrel_button', False):
                self._pre_barrel_mode = None
                self._active_barrel_hold = None
                self._pending_barrel_restore = False
                self._mouse_barrel_drag_start = None
                self._mouse_barrel_dragging = False

        # Rule 2: Block cursor mode when canvas is hidden
        if not self.ink_visible and new_mode == ToolMode.CURSOR:
            return

        if new_mode == ToolMode.CURSOR:
            self._reset_barrel_latches()
            self._pre_barrel_mode = None
            self._active_barrel_hold = None
            self._pending_barrel_restore = False

        if self.mode == ToolMode.SELECT and new_mode != ToolMode.SELECT:
            had_selection = list(self.selected_path_indices)
            self._cancel_selection_interaction()
            self.selected_path_indices.clear()
            self._recalculate_master_obb()
            self.selection_start_master_obb = None
            self.is_lassoing = False
            self.lasso_path = None
            self._lasso_last_pos = None
            if had_selection:
                dirty = QRectF()
                for idx in had_selection:
                    if idx < len(self.paths):
                        dirty = dirty.united(self._stroke_bounds(self.paths[idx]))
                self._rebake_cache(dirty_rect=dirty if not dirty.isEmpty() else None)
            self._update_scene()
        else:
            self.selection_action = None
            self.selection_start_states.clear()

        self.mode = new_mode

        unhiding = False
        if not self.ink_visible and new_mode != ToolMode.CURSOR:
            self.ink_visible = True
            unhiding = True

        # Never let an opaque Whiteboard/Blackboard wall become click-through in Cursor mode
        if new_mode == ToolMode.CURSOR and self.bg_mode != BackgroundMode.TRANSPARENT:
            self._bg_anim.stop()
            self.bg_mode = BackgroundMode.TRANSPARENT
            self._current_bg_color = QColor(self._bg_colors[BackgroundMode.TRANSPARENT])
            self.signals.background_changed.emit(BackgroundMode.TRANSPARENT)
            self._update_scene()

        if new_mode != ToolMode.SELECT and not (self.tablet_foreground_mode and new_mode != ToolMode.CURSOR):
            self._restore_foreground_and_noactivate()
        elif new_mode != ToolMode.CURSOR:
            self._warn_if_foreground_elevated()

        _set_idle_power_mode(new_mode == ToolMode.CURSOR or not self.ink_visible)
        if unhiding:
            if self._hidden_by_visibility:
                self._hidden_by_visibility = False
                self.show()
            if self.paths:
                self._rebake_cache(exclude_indices=self.selected_path_indices or None)
        self.set_click_through(new_mode == ToolMode.CURSOR or not self.ink_visible)
        if (
            self.tablet_foreground_mode
            and self.ink_visible
            and new_mode != ToolMode.CURSOR
            and not getattr(self, '_from_barrel_button', False)
            and not getattr(self, '_from_tablet_eraser', False)
        ):
            self._activate_for_tablet_profile()
        self._update_cursor()
        if unhiding:
            self.signals.visibility_changed.emit(True)
            self._update_scene()
        self._sync_scoped_hotkeys()

    def toggle_cursor_mode(self):
        """Toggle click-through Cursor mode without hiding existing annotations (blocked while canvas is disabled)."""
        if not self.ink_visible:
            return

        if self.mode == ToolMode.CURSOR:
            restore_mode = self._cursor_return_mode
            if restore_mode == ToolMode.CURSOR:
                restore_mode = ToolMode.PEN
            self.set_mode(restore_mode)
            self._emit_mode_sync_signal(restore_mode)
        else:
            self._cursor_return_mode = self.mode
            self.set_mode(ToolMode.CURSOR)
            self._emit_mode_sync_signal(ToolMode.CURSOR)

    def set_shape(self, shape_type):
        self.current_shape = shape_type
        self.set_mode(ToolMode.SHAPE)

    def set_color(self, hex_color):
        if self.mode == ToolMode.SELECT and self.selected_path_indices:
            recolor_items = []
            dirty = QRectF()
            for idx in self.selected_path_indices:
                if idx < len(self.paths):
                    c = QColor(hex_color)
                    c.setAlpha(255)
                    before = QColor(self.paths[idx]['pen'].color())
                    if before == c:
                        continue
                    recolor_items.append({
                        'object': self.paths[idx],
                        'before': before,
                        'after': QColor(c),
                    })
                    self.paths[idx]['pen'].setColor(c)
                    dirty = dirty.united(self._stroke_bounds(self.paths[idx]))
            if recolor_items:
                self._record_undo({'type': 'recolor', 'items': recolor_items})
            if not dirty.isEmpty():
                self._update_scene(dirty.toAlignedRect().adjusted(-8, -8, 8, 8))
            else:
                self._update_scene()
            return

        if self.mode == ToolMode.HIGHLIGHTER:
            self.highlighter_color = QColor(hex_color)
        else:
            self.pen_color = QColor(hex_color)
        self._update_cursor()

    def _on_bg_anim_step(self, color):
        self._current_bg_color = color
        self._update_scene()

    def _on_bg_anim_finished(self):
        target_color = self._bg_colors.get(self.bg_mode, QColor(0, 0, 0, 2))
        self._current_bg_color = target_color
        self._update_scene()

    def toggle_background(self):
        next_mode = (self.bg_mode + 1) % 3
        self.bg_mode = next_mode

        # Auto-recover drawing interaction if entering Whiteboard or Blackboard
        if next_mode != BackgroundMode.TRANSPARENT:
            if not self.ink_visible:
                self.ink_visible = True
                if self._hidden_by_visibility:
                    self._hidden_by_visibility = False
                    self.show()
                if self.paths:
                    self._rebake_cache(exclude_indices=self.selected_path_indices or None)
                self.signals.visibility_changed.emit(True)
            if self.mode == ToolMode.CURSOR:
                self.set_mode(ToolMode.PEN)
                self._emit_mode_sync_signal(ToolMode.PEN)
            else:
                _set_idle_power_mode(False)
                self.set_click_through(False)
                if self._should_preserve_tablet_foreground():
                    self._activate_for_tablet_profile()
        else:
            _set_idle_power_mode(not self.ink_visible or self.mode == ToolMode.CURSOR)
            self.set_click_through(not self.ink_visible or self.mode == ToolMode.CURSOR)

        self.signals.background_changed.emit(self.bg_mode)
        self._sync_scoped_hotkeys()

        # Trigger smooth 220ms cross-fade animation
        start_color = QColor(self._current_bg_color)
        target_color = self._bg_colors[self.bg_mode]

        self._bg_anim.stop()
        self._bg_anim.setStartValue(start_color)
        self._bg_anim.setEndValue(target_color)
        self._bg_anim.start()

    def toggle_visibility(self):
        while QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()
        self._restore_timer.stop()
        if self.ink_visible:
            self._finish_erase_action()
        restore_mode = None
        if self.ink_visible:
            restore_mode = self._pre_barrel_mode if self._pre_barrel_mode is not None else self._pre_eraser_mode
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self.current_path = None
        self.current_pen = None
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._pre_eraser_mode = None
        self._pre_barrel_mode = None
        self._active_barrel_hold = None
        self._pending_barrel_restore = False
        self._reset_barrel_latches()
        self._wheel_size_accum = 0
        self.ink_visible = not self.ink_visible
        if not self.ink_visible:
            self._cancel_selection_interaction()
            if self.mode == ToolMode.SELECT and self.selected_path_indices:
                self.selected_path_indices.clear()
                self._recalculate_master_obb()
            if restore_mode is not None and restore_mode != self.mode and restore_mode != ToolMode.CURSOR:
                self.mode = restore_mode
                self._update_cursor()
                self._emit_mode_sync_signal(restore_mode)
            self._restore_foreground_and_noactivate()
            self._release_live_buffer()
            self.canvas_cache.clear()
            if self._has_been_shown and self.isVisible():
                self._hidden_by_visibility = True
                self.hide()
            _set_idle_power_mode(True)
        else:
            _set_idle_power_mode(self.mode == ToolMode.CURSOR)
            if self._hidden_by_visibility:
                self._hidden_by_visibility = False
                self.show()
            if self.paths:
                self._rebake_cache(exclude_indices=self.selected_path_indices or None)
        self.set_click_through(not self.ink_visible or self.mode == ToolMode.CURSOR)
        if self.ink_visible and self.tablet_foreground_mode and self.mode != ToolMode.CURSOR:
            self._activate_for_tablet_profile()
        if self.ink_visible and callable(getattr(self, '_z_order_callback', None)):
            self._z_order_callback()
        self.signals.visibility_changed.emit(self.ink_visible)
        self._sync_scoped_hotkeys()
        self._update_scene()

    def set_click_through(self, enabled):
        changed = (self.is_click_through != enabled)
        self.is_click_through = enabled
        add_flags = WS_EX_LAYERED | (WS_EX_TRANSPARENT if enabled else 0)
        remove_flags = 0 if enabled else WS_EX_TRANSPARENT
        if enabled or (not self.tablet_foreground_mode and self.mode != ToolMode.SELECT):
            add_flags |= WS_EX_NOACTIVATE
        elif self.tablet_foreground_mode:
            remove_flags |= WS_EX_NOACTIVATE
        # Flush Win32 hit-testing and re-assert HWND_TOPMOST on return to drawing
        insert_after = HWND_TOPMOST if (changed or not enabled) else None
        _apply_win32_exstyle(self, add_flags=add_flags, remove_flags=remove_flags, insert_after=insert_after)
        if not enabled and callable(getattr(self, '_z_order_callback', None)):
            self._z_order_callback()

    def wheelEvent(self, event):
        pos_fn = getattr(event, 'position', None)
        if pos_fn is not None and not _is_finite_pt(pos_fn()):
            event.ignore()
            return
        mods = event.modifiers() | QApplication.queryKeyboardModifiers()
        can_resize = (
            self.ink_visible
            and not self.is_click_through
            and self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER, ToolMode.ERASER, ToolMode.SHAPE)
            and not self.drawing
            and not getattr(self, '_tablet_active', False)
            and not (event.buttons() & Qt.MouseButton.LeftButton)
            and (mods & Qt.KeyboardModifier.ShiftModifier)
            and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier))
        )
        if not can_resize:
            event.ignore()
            return

        delta = event.angleDelta()
        raw_delta = delta.y() if delta.y() != 0 else delta.x()
        if raw_delta:
            if self._wheel_size_accum and ((raw_delta > 0) != (self._wheel_size_accum > 0)):
                self._wheel_size_accum = 0
            self._wheel_size_accum += raw_delta
            steps = int(self._wheel_size_accum / 120)
            if steps != 0:
                self._wheel_size_accum -= steps * 120
                self._step_size(steps)
        event.accept()

    # ── Pen helpers ──

    def _get_current_pen(self):
        if self.mode == ToolMode.HIGHLIGHTER:
            color = QColor(self.highlighter_color)
            color.setAlpha(255)
            return QPen(color, self.highlighter_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        elif self.mode == ToolMode.ERASER:
            # Transparent pen: eraser works by removing strokes, not by drawing.
            # Strokes with mode==ERASER are never baked to cache (_bake_stroke_to_cache skips them).
            return QPen(QColor(0, 0, 0, 0), self.eraser_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        else:
            return QPen(self.pen_color, self.pen_size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    def _build_shape_path(self, start_pt, end_pt, shape_type, shift_held):
        path = QPainterPath()
        rect = QRectF(start_pt, end_pt).normalized()

        if shift_held:
            # Force 1:1 aspect ratio based on max dimension
            side = max(rect.width(), rect.height())
            
            # Determine direction of drag to anchor at start_pt correctly
            dx = 1 if end_pt.x() >= start_pt.x() else -1
            dy = 1 if end_pt.y() >= start_pt.y() else -1
            
            end_x = start_pt.x() + (side * dx)
            end_y = start_pt.y() + (side * dy)
            rect = QRectF(start_pt, QPointF(end_x, end_y)).normalized()
            
            # For Line and Arrow, just snap angle to 45 degree increments
            if shape_type in (ShapeType.LINE, ShapeType.ARROW):
                angle = math.atan2(end_pt.y() - start_pt.y(), end_pt.x() - start_pt.x())
                # snap to 45 degrees
                snapped_angle = round(angle / (math.pi/4)) * (math.pi/4)
                length = math.hypot(end_pt.x() - start_pt.x(), end_pt.y() - start_pt.y())
                end_pt = QPointF(start_pt.x() + length * math.cos(snapped_angle), start_pt.y() + length * math.sin(snapped_angle))

        if shape_type == ShapeType.LINE:
            path.moveTo(start_pt)
            path.lineTo(end_pt)
        elif shape_type == ShapeType.ARROW:
            path.moveTo(start_pt)
            path.lineTo(end_pt)
            # draw arrow head
            angle = math.atan2(end_pt.y() - start_pt.y(), end_pt.x() - start_pt.x())
            arrow_len = math.hypot(end_pt.x() - start_pt.x(), end_pt.y() - start_pt.y())
            head_len = min(arrow_len * 0.4, max(12.0, self.pen_size * 3.5)) if arrow_len > 0 else 0
            
            angle_left = angle - math.pi/7
            wing_left = QPointF(end_pt.x() - head_len * math.cos(angle_left), end_pt.y() - head_len * math.sin(angle_left))
            path.moveTo(end_pt)
            path.lineTo(wing_left)
            
            angle_right = angle + math.pi/7
            wing_right = QPointF(end_pt.x() - head_len * math.cos(angle_right), end_pt.y() - head_len * math.sin(angle_right))
            path.moveTo(end_pt)
            path.lineTo(wing_right)
        elif shape_type == ShapeType.RECTANGLE:
            path.addRect(rect)
        elif shape_type == ShapeType.ROUNDED_RECTANGLE:
            # Radius scales slightly with shape size, capped
            radius = min(rect.width(), rect.height()) * 0.15
            path.addRoundedRect(rect, radius, radius)
        elif shape_type == ShapeType.CIRCLE:
            path.addEllipse(rect)
        elif shape_type == ShapeType.TRIANGLE:
            if shift_held:
                # Right angle triangle (90 deg at bottom-left)
                path.moveTo(rect.left(), rect.top())
                path.lineTo(rect.left(), rect.bottom())
                path.lineTo(rect.right(), rect.bottom())
            else:
                # Isosceles triangle
                path.moveTo(rect.center().x(), rect.top())
                path.lineTo(rect.right(), rect.bottom())
                path.lineTo(rect.left(), rect.bottom())
            path.closeSubpath()
        return path

    @staticmethod
    def _eval_quad_segments(sx, sy, cx, cy, ex, ey, p_s, p_e, base_width):
        """Subdivide one quadratic Bezier using control-polygon length & curvature flatness."""
        if not (
            math.isfinite(sx) and math.isfinite(sy)
            and math.isfinite(cx) and math.isfinite(cy)
            and math.isfinite(ex) and math.isfinite(ey)
        ):
            return []
        bw = min(200.0, max(1.0, float(base_width))) if math.isfinite(base_width) else 1.0
        ps = min(1.0, max(0.05, float(p_s))) if math.isfinite(p_s) else 1.0
        pe = min(1.0, max(0.05, float(p_e))) if math.isfinite(p_e) else 1.0
        leg1 = math.hypot(cx - sx, cy - sy)
        leg2 = math.hypot(ex - cx, ey - cy)
        poly_len = leg1 + leg2
        if not math.isfinite(poly_len) or poly_len <= 1e-4:
            return []
        if poly_len < 0.35:
            avg_p = max(0.05, (ps + pe) * 0.5)
            return [(sx, sy, ex, ey, max(1.0, min(200.0, bw * avg_p)))]
        mx = (sx + ex) * 0.5
        my = (sy + ey) * 0.5
        dev = math.hypot(cx - mx, cy - my)
        steps_len = int(math.ceil(poly_len / 6.0))
        steps_curv = int(math.ceil(math.sqrt(dev * 2.5)))
        steps = max(2, min(48, max(steps_len, steps_curv)))
        inv_steps = 1.0 / steps
        segs = []
        lx, ly = sx, sy
        for step in range(1, steps + 1):
            t = step * inv_steps
            om_t = 1.0 - t
            bx = om_t * om_t * sx + 2.0 * om_t * t * cx + t * t * ex
            by = om_t * om_t * sy + 2.0 * om_t * t * cy + t * t * ey
            t_mid = t - 0.5 * inv_steps
            sub_p = ps * (1.0 - t_mid) + pe * t_mid
            segs.append((lx, ly, bx, by, max(1.0, min(200.0, bw * max(0.05, sub_p)))))
            lx, ly = bx, by
        return segs

    @staticmethod
    def _draw_stroke(painter, path, pen, mode, points=None, pressures=None):
        """Draw a stroke. If points/pressures are provided, render with per-segment
        variable width for pen tablet pressure sensitivity. Otherwise, draw with
        a single fixed-width pen (mouse input / shapes)."""
        if mode == ToolMode.HIGHLIGHTER:
            painter.setOpacity(0.38)
        else:
            painter.setOpacity(1.0)

        # Handle single-click / multi-point zero-span dots cleanly BEFORE variable-width/path branches
        if mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER):
            if points and len(points) >= 1 and _is_finite_pt(points[0]):
                brect_pts = path.boundingRect() if path is not None else QRectF()
                if (
                    len(points) <= 2 and _is_finite_pt(points[-1])
                    and math.hypot(points[-1].x() - points[0].x(), points[-1].y() - points[0].y()) < 0.5
                ) or (len(points) > 2 and _is_finite_rect(brect_pts) and brect_pts.width() < 0.5 and brect_pts.height() < 0.5):
                    dot_pen = QPen(pen)
                    if mode == ToolMode.PEN and pressures:
                        valid_ps = [min(1.0, max(0.05, float(pr))) for pr in pressures if math.isfinite(pr)]
                        avg_p = (sum(valid_ps) / len(valid_ps)) if valid_ps else 1.0
                        dot_pen.setWidthF(max(1.0, min(200.0, pen.widthF() * avg_p)))
                    painter.setPen(dot_pen)
                    painter.drawPoint(points[0])
                    painter.setOpacity(1.0)
                    return

        # Variable-width or constant light-pressure rendering (pen tablet)
        if (
            points is not None
            and pressures is not None
            and len(points) > 1
            and len(pressures) >= len(points)
            and mode == ToolMode.PEN
        ):
            clean_p = [min(1.0, max(0.05, float(pr))) if math.isfinite(pr) else 1.0 for pr in pressures[:len(points)]]
            min_p = min(clean_p)
            max_p = max(clean_p)
            if (max_p - min_p) > 0.01:
                base_width = min(200.0, max(1.0, pen.widthF()))
                var_pen = QPen(pen.color(), 1.0, Qt.PenStyle.SolidLine, pen.capStyle(), pen.joinStyle())
                n = len(points)
                if n == 2:
                    avg_p = max(0.05, (clean_p[0] + clean_p[1]) * 0.5)
                    var_pen.setWidthF(max(1.0, min(200.0, base_width * avg_p)))
                    painter.setPen(var_pen)
                    if _is_finite_pt(points[0]) and _is_finite_pt(points[1]):
                        painter.drawLine(points[0], points[1])
                else:
                    def _draw_quad(s_pt, c_pt, e_pt, p_s, p_e):
                        for x0, y0, x1, y1, w in OverlayWindow._eval_quad_segments(
                            s_pt.x(), s_pt.y(), c_pt.x(), c_pt.y(), e_pt.x(), e_pt.y(), p_s, p_e, base_width
                        ):
                            var_pen.setWidthF(w)
                            painter.setPen(var_pen)
                            painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))

                    m_prev = (points[0] + points[1]) * 0.5
                    _draw_quad(points[0], points[0], m_prev, clean_p[0], (clean_p[0] + clean_p[1]) * 0.5)
                    for k in range(1, n - 2):
                        m_next = (points[k] + points[k + 1]) * 0.5
                        p_start = (clean_p[k - 1] + clean_p[k]) * 0.5
                        p_end = (clean_p[k] + clean_p[k + 1]) * 0.5
                        _draw_quad(m_prev, points[k], m_next, p_start, p_end)
                        m_prev = m_next
                    p_last_start = (clean_p[n - 3] + clean_p[n - 2]) * 0.5 if n > 2 else clean_p[0]
                    _draw_quad(m_prev, points[n - 2], points[n - 1], p_last_start, clean_p[n - 1])

                painter.setOpacity(1.0)
                return
            elif abs(clean_p[0] - 1.0) > 0.01:
                flat_pen = QPen(pen)
                flat_pen.setWidthF(max(1.0, min(200.0, pen.widthF() * clean_p[0])))
                painter.setPen(flat_pen)
                painter.drawPath(path)
                painter.setOpacity(1.0)
                return

        if mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER):
            brect = path.boundingRect()
            if _is_finite_rect(brect) and brect.width() < 0.5 and brect.height() < 0.5 and path.elementCount() > 0:
                el0 = path.elementAt(0)
                if math.isfinite(el0.x) and math.isfinite(el0.y):
                    painter.setPen(pen)
                    painter.drawPoint(QPointF(el0.x, el0.y))
                painter.setOpacity(1.0)
                return

        # Fixed-width fallback (mouse input, shapes, or uniform-pressure strokes)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.setOpacity(1.0)

    # ── Cache management ──
    
    @staticmethod
    def _expand_obb_to_handle_frame(obb, half_w=0.0, min_dim=28.0):
        """Expand canonical centerline OBB by ink half-width, then guarantee min_dim orthogonal handle box."""
        if obb is None or obb.size() < 4:
            return obb
        tl, tr, br, bl = obb.at(0), obb.at(1), obb.at(2), obb.at(3)
        vx, vy = tr.x() - tl.x(), tr.y() - tl.y()
        hx, hy = bl.x() - tl.x(), bl.y() - tl.y()
        w = math.hypot(vx, vy)
        h = math.hypot(hx, hy)
        if w >= 1e-3:
            uwx, uwy = vx / w, vy / w
        elif h >= 1e-3:
            uwx, uwy = hy / h, -hx / h
        else:
            uwx, uwy = 1.0, 0.0
        # Enforce strict orthogonality so sheared polygons never distort handles
        if h >= 1e-3:
            raw_uhx, raw_uhy = hx / h, hy / h
            dot = uwx * raw_uhx + uwy * raw_uhy
            if abs(dot) > 1e-4:
                uhx, uhy = -uwy, uwx
                # Refit orthogonal AABB of the polygon corners if sheared
                rect = obb.boundingRect().adjusted(-half_w, -half_w, half_w, half_w)
                if rect.width() < min_dim:
                    pad_w = (min_dim - rect.width()) * 0.5
                    rect.adjust(-pad_w, 0, pad_w, 0)
                if rect.height() < min_dim:
                    pad_h = (min_dim - rect.height()) * 0.5
                    rect.adjust(0, -pad_h, 0, pad_h)
                return QPolygonF(rect)
            uhx, uhy = raw_uhx, raw_uhy
        else:
            uhx, uhy = -uwy, uwx
        cx = (tl.x() + br.x()) * 0.5
        cy = (tl.y() + br.y()) * 0.5
        hw = max(w + half_w * 2.0, min_dim) * 0.5
        hh = max(h + half_w * 2.0, min_dim) * 0.5
        return QPolygonF([
            QPointF(cx - uwx * hw - uhx * hh, cy - uwy * hw - uhy * hh),
            QPointF(cx + uwx * hw - uhx * hh, cy + uwy * hw - uhy * hh),
            QPointF(cx + uwx * hw + uhx * hh, cy + uwy * hw + uhy * hh),
            QPointF(cx - uwx * hw + uhx * hh, cy - uwy * hw + uhy * hh),
        ])

    def _recalculate_master_obb(self):
        if not self.selected_path_indices:
            self.master_obb = None
            self._selection_raw_obb = None
            return

        MIN_DIM = 28.0
        # Single selection: preserve true rotated OBB (expanded by ink half-width + MIN_DIM handle box)
        if len(self.selected_path_indices) == 1:
            idx = self.selected_path_indices[0]
            if idx < len(self.paths):
                stroke = self.paths[idx]
                obb = stroke.get('obb')
                half_w = stroke['pen'].widthF() * 0.5 if stroke.get('pen') else 0.0
                if isinstance(obb, QPolygonF) and obb.size() >= 4:
                    self._selection_raw_obb = QPolygonF(obb)
                    self.master_obb = self._expand_obb_to_handle_frame(obb, half_w=half_w, min_dim=MIN_DIM)
                    return

        # Multi-selection or fallback: axis-aligned ink-expanded bounding box of all strokes
        master_rect = QRectF()
        raw_rect = QRectF()
        for idx in self.selected_path_indices:
            if idx < len(self.paths):
                stroke = self.paths[idx]
                obb = stroke.get('obb', stroke['path'].boundingRect())
                rect = obb if isinstance(obb, QRectF) else obb.boundingRect()
                raw_rect = rect if raw_rect.isNull() else raw_rect.united(rect)
                half_w = stroke['pen'].widthF() * 0.5 if stroke.get('pen') else 0.0
                ink_rect = rect.adjusted(-half_w, -half_w, half_w, half_w)
                master_rect = ink_rect if master_rect.isNull() else master_rect.united(ink_rect)

        if master_rect.isNull():
            self.master_obb = None
            self._selection_raw_obb = None
            return
        self._selection_raw_obb = QPolygonF(raw_rect)
        if master_rect.width() < MIN_DIM:
            pad_w = (MIN_DIM - master_rect.width()) * 0.5
            master_rect.adjust(-pad_w, 0, pad_w, 0)
        if master_rect.height() < MIN_DIM:
            pad_h = (MIN_DIM - master_rect.height()) * 0.5
            master_rect.adjust(0, -pad_h, 0, pad_h)

        self.master_obb = QPolygonF(master_rect)


    def _get_selection_handles(self, obb):
        # obb is a QPolygonF with at least 4 points (0: TL, 1: TR, 2: BR, 3: BL).
        # Resizing is handled directly from the OBB corners and sides.
        if obb is None or obb.size() < 4:
            return QPointF(), QPointF()
            
        tl = obb.at(0)
        tr = obb.at(1)
        br = obb.at(2)
        bl = obb.at(3)
        
        # Unit vector along top edge (TL -> TR): width axis (rightward)
        v_top = QPointF(tr.x() - tl.x(), tr.y() - tl.y())
        len_top = math.hypot(v_top.x(), v_top.y())
        if len_top > 0:
            u_right = QPointF(v_top.x() / len_top, v_top.y() / len_top)
        else:
            u_right = QPointF(1.0, 0.0)
            
        # Unit vector along right edge (TR -> BR): height axis (downward)
        v_right = QPointF(br.x() - tr.x(), br.y() - tr.y())
        len_right = math.hypot(v_right.x(), v_right.y())
        if len_right > 0:
            u_down = QPointF(v_right.x() / len_right, v_right.y() / len_right)
        else:
            u_down = QPointF(0.0, 1.0)
            
        u_up = QPointF(-u_down.x(), -u_down.y())
        u_left = QPointF(-u_right.x(), -u_right.y())
        
        # 1. Rotation handle: extends straight UP from top center
        top_center = QPointF((tl.x() + tr.x()) / 2, (tl.y() + tr.y()) / 2)
        rot_center = QPointF(top_center.x() + u_up.x() * 28, top_center.y() + u_up.y() * 28)
        
        # 2. Delete handle: offset outward from Top-Right corner
        del_center = QPointF(tr.x() + u_right.x() * 16 + u_up.x() * 16,
                             tr.y() + u_right.y() * 16 + u_up.y() * 16)
                             
        # --- Collision avoidance between handles ---
        MIN_DIST = 32.0
        
        # Check collision between Rotate and Delete (common on thin vertical shapes)
        d_rot_del = math.hypot(del_center.x() - rot_center.x(), del_center.y() - rot_center.y())
        if d_rot_del < MIN_DIST:
            overlap = MIN_DIST - d_rot_del
            del_center = QPointF(del_center.x() + u_right.x() * (overlap + 6),
                                 del_center.y() + u_right.y() * (overlap + 6))
            rot_center = QPointF(rot_center.x() + u_up.x() * 6,
                                 rot_center.y() + u_up.y() * 6)
                                 
        return rot_center, del_center

    def _path_fully_contained(self, lasso_path, stroke):
        if lasso_path is None or lasso_path.isEmpty():
            return False

        stroke_rect = self._stroke_bounds(stroke)
        lasso_rect = lasso_path.boundingRect()
        if not lasso_rect.intersects(stroke_rect):
            return False
        if lasso_path.contains(stroke_rect):
            return True

        # Sample evaluated curve segments directly (zero QPainterPathStroker fill-polygon bloat)
        raw_pts = stroke.get('points')
        half_w = max(1.0, stroke.get('pen', QPen()).widthF() * 0.5)
        if raw_pts:
            pts = self._eval_curve_polyline(raw_pts)
            for p in pts:
                if not lasso_path.contains(p):
                    return False
            for a, b in zip(pts, pts[1:]):
                dx, dy = b.x() - a.x(), b.y() - a.y()
                dist = math.hypot(dx, dy)
                if not math.isfinite(dist):
                    return False
                steps = min(256, max(1, int(math.ceil(dist / 8.0))))
                nx, ny = ((-dy / dist) * half_w, (dx / dist) * half_w) if dist > 1e-6 else (0.0, 0.0)
                for step in range(steps + 1):
                    r = step / steps
                    cx = a.x() + dx * r
                    cy = a.y() + dy * r
                    if not lasso_path.contains(QPointF(cx, cy)):
                        return False
                    if dist > 1e-6 and half_w > 2.0:
                        if not lasso_path.contains(QPointF(cx + nx, cy + ny)) or not lasso_path.contains(QPointF(cx - nx, cy - ny)):
                            return False
            return True

        for poly in stroke['path'].toSubpathPolygons():
            poly_pts = list(poly)
            for start, end in zip(poly_pts, poly_pts[1:]):
                distance = math.hypot(end.x() - start.x(), end.y() - start.y())
                if not math.isfinite(distance):
                    return False
                steps = min(256, max(1, int(math.ceil(distance / 8.0))))
                for step in range(steps + 1):
                    ratio = step / steps
                    point = QPointF(
                        start.x() + (end.x() - start.x()) * ratio,
                        start.y() + (end.y() - start.y()) * ratio,
                    )
                    if not lasso_path.contains(point):
                        return False
        return True

    def _capture_selection_states(self, indices):
        states = []
        for idx in indices:
            if 0 <= idx < len(self.paths):
                stroke = self.paths[idx]
                states.append({
                    'object': stroke,
                    'index': idx,
                    'path': QPainterPath(stroke['path']),
                    'obb': QPolygonF(stroke.get('obb', QPolygonF(stroke['path'].boundingRect()))),
                    'points': [QPointF(pt) for pt in stroke['points']] if stroke.get('points') is not None else None,
                    'pen_width': stroke['pen'].widthF(),
                    'unclamped_width': float(stroke.get('unclamped_width', stroke['pen'].widthF())),
                    'raw_unclamped_width': stroke.get('unclamped_width'),
                    'pen_color': QColor(stroke['pen'].color()),
                })
        return states

    def _record_selection_transform(self):
        if not self.selection_start_states:
            return
        id_to_idx = {id(s): i for i, s in enumerate(self.paths)}
        active_t = getattr(self, '_selection_active_transform', None)
        if active_t is not None and not active_t.isIdentity():
            inv_t, ok = active_t.inverted()
            if ok:
                deltas = []
                for before in self.selection_start_states:
                    stroke = before.get('object')
                    if stroke is None and 0 <= before.get('index', -1) < len(self.paths):
                        stroke = self.paths[before['index']]
                    if stroke is None or id(stroke) not in id_to_idx:
                        continue
                    old_w = float(before.get('pen_width', stroke['pen'].widthF()))
                    new_w = float(stroke['pen'].widthF())
                    deltas.append({
                        'object': stroke,
                        'forward': QTransform(active_t),
                        'inverse': QTransform(inv_t),
                        'old_width': old_w,
                        'new_width': new_w,
                        'old_unclamped': before.get('raw_unclamped_width'),
                        'new_unclamped': stroke.get('unclamped_width'),
                    })
                if deltas:
                    self._record_undo({'type': 'transform', 'deltas': deltas})
                return

        changed = []
        for before in self.selection_start_states:
            stroke = before.get('object')
            if stroke is None and 0 <= before.get('index', -1) < len(self.paths):
                stroke = self.paths[before['index']]
            if stroke is None or id(stroke) not in id_to_idx:
                continue
            after = self._capture_selection_states([id_to_idx[id(stroke)]])[0]
            geometry_changed = (
                before['path'] != after['path']
                or before['obb'] != after['obb']
                or before.get('pen_width') not in (None, after.get('pen_width'))
                or before.get('raw_unclamped_width') != after.get('raw_unclamped_width')
                or before.get('points') != after.get('points')
            )
            if geometry_changed:
                changed.append({'object': stroke, 'before': before, 'after': after})
        if changed:
            self._record_undo({'type': 'transform', 'states': changed})

    @staticmethod
    def _measure_selection_ink_span(start_obb, states):
        """Measure true pre-gesture stroke extent (ink_w, ink_h) projected along start_obb axes."""
        if start_obb is None or start_obb.size() < 4 or not states:
            return None
        tl, tr, bl = start_obb.at(0), start_obb.at(1), start_obb.at(3)
        w_edge = math.hypot(tr.x() - tl.x(), tr.y() - tl.y())
        h_edge = math.hypot(bl.x() - tl.x(), bl.y() - tl.y())
        u_rx = (tr.x() - tl.x()) / w_edge if w_edge >= 1e-6 else 1.0
        u_ry = (tr.y() - tl.y()) / w_edge if w_edge >= 1e-6 else 0.0
        if h_edge >= 1e-6:
            u_dx, u_dy = (bl.x() - tl.x()) / h_edge, (bl.y() - tl.y()) / h_edge
        else:
            u_dx, u_dy = -u_ry, u_rx
        min_rx = min_dy = float('inf')
        max_rx = max_dy = float('-inf')
        for state in states:
            obb = state.get('obb')
            if obb is None or obb.isEmpty():
                rect = state['path'].boundingRect()
                if rect.isNull():
                    continue
                pts = (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft())
            else:
                pts = (obb.at(i) for i in range(obb.size()))
            for pt in pts:
                rx = pt.x() * u_rx + pt.y() * u_ry
                dy = pt.x() * u_dx + pt.y() * u_dy
                if rx < min_rx:
                    min_rx = rx
                if rx > max_rx:
                    max_rx = rx
                if dy < min_dy:
                    min_dy = dy
                if dy > max_dy:
                    max_dy = dy
        if min_rx == float('inf'):
            return None
        return (max(0.0, max_rx - min_rx), max(0.0, max_dy - min_dy))

    def _clamp_selection_scale(self, raw_sx, raw_sy, width, height, active_corner, shift_held):
        """Clamp selection scale cumulatively so strokes never collapse invisible or explode past canvas limits."""
        MIN_MAJOR_PX = 12.0
        MIN_AXIS_PX = 4.0
        MIN_MASTER_PX = 4.0
        ref_dim = max(float(self.width()), float(self.height()), 1920.0)
        MAX_DIM_PX = min(32768.0, ref_dim * 2.0)

        sx = max(0.02, min(50.0, raw_sx if math.isfinite(raw_sx) else 1.0))
        sy = max(0.02, min(50.0, raw_sy if math.isfinite(raw_sy) else 1.0))

        active_x = active_corner not in (4, 6) or shift_held
        active_y = active_corner not in (5, 7) or shift_held
        uniform = bool(shift_held)
        if active_corner in (4, 6):
            sx = sy if shift_held else 1.0
        elif active_corner in (5, 7):
            sy = sx if shift_held else 1.0
        elif shift_held:
            u = max(sx, sy)
            sx = sy = u

        ink_w, ink_h = self._selection_ink_span if self._selection_ink_span is not None else (width, height)

        min_sx = min(1.0, MIN_MASTER_PX / max(width, 1.0))
        min_sy = min(1.0, MIN_MASTER_PX / max(height, 1.0))
        if ink_w > 1e-3:
            min_sx = max(min_sx, min(1.0, MIN_AXIS_PX / ink_w))
        if ink_h > 1e-3:
            min_sy = max(min_sy, min(1.0, MIN_AXIS_PX / ink_h))

        max_sx = max(1.0, min(50.0, MAX_DIM_PX / max(width, ink_w, 1.0)))
        max_sy = max(1.0, min(50.0, MAX_DIM_PX / max(height, ink_h, 1.0)))

        if not active_x:
            min_sx = max_sx = 1.0
        if not active_y:
            min_sy = max_sy = 1.0

        ink_max = max(ink_w, ink_h)
        target_major = min(ink_max, MIN_MAJOR_PX) if ink_max > 1e-3 else 0.0

        if uniform:
            min_u = max(min_sx, min_sy)
            if target_major > 0.0:
                min_u = max(min_u, min(1.0, target_major / ink_max))
            max_u = min(max_sx, max_sy)
            if min_u > max_u:
                min_u = min(1.0, max_u)
            u = max(min_u, min(max_u, sx))
            return u, u, ink_w, ink_h

        sx = max(min_sx, min(max_sx, sx))
        sy = max(min_sy, min(max_sy, sy))
        if target_major > 0.0:
            new_w = ink_w * sx
            new_h = ink_h * sy
            if max(new_w, new_h) < target_major - 1e-6:
                if active_x and (not active_y or new_w > new_h or (abs(new_w - new_h) <= 1e-6 and ink_w >= ink_h)):
                    if ink_w > 1e-3:
                        sx = max(sx, min(max_sx, target_major / ink_w))
                elif active_y and ink_h > 1e-3:
                    sy = max(sy, min(max_sy, target_major / ink_h))
        return sx, sy, ink_w, ink_h

    def _begin_selection_scale(self, event, corner_index):
        self.selection_action = 'scale'
        self.selection_scale_handle = corner_index
        self.selection_start_pos = event.position()
        self.selection_start_master_obb = QPolygonF(self.master_obb)
        self.selection_start_states = self._capture_selection_states(
            self.selected_path_indices
        )
        self._selection_ink_span = self._measure_selection_ink_span(
            self.selection_start_master_obb, self.selection_start_states
        )
        self._selection_start_raw_obb = (
            QPolygonF(self._selection_raw_obb) if self._selection_raw_obb is not None else None
        )
        self._selection_active_transform = None
        center = QPointF(
            (self.master_obb.at(0).x() + self.master_obb.at(2).x()) / 2,
            (self.master_obb.at(0).y() + self.master_obb.at(2).y()) / 2,
        )
        self.selection_start_center = center
        self.selection_resize_pending = True
        dirty = self._selection_dirty_rect()
        self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
        event.accept()

    @staticmethod
    def _distance_to_segment(point, start, end):
        dx = end.x() - start.x()
        dy = end.y() - start.y()
        length_sq = dx * dx + dy * dy
        if length_sq <= 1e-9:
            return math.hypot(point.x() - start.x(), point.y() - start.y())
        t = max(0.0, min(1.0, (
            (point.x() - start.x()) * dx + (point.y() - start.y()) * dy
        ) / length_sq))
        nearest = QPointF(start.x() + t * dx, start.y() + t * dy)
        return math.hypot(point.x() - nearest.x(), point.y() - nearest.y())

    # ── Cache management (Sparse 256x256 HiDPI Tile Engine) ──

    def _ensure_backing_store_current(self):
        if not hasattr(self, 'canvas_cache'):
            return
        size = self.size()
        if size.width() <= 0 or size.height() <= 0:
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        if (
            size.width() != self.canvas_cache.width
            or size.height() != self.canvas_cache.height
            or abs(dpr - self.canvas_cache.dpr) > 1e-4
        ):
            self._sync_dpi_backing_store()

    def _sync_dpi_backing_store(self):
        if not hasattr(self, 'paths'):
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        size = self.size()
        if size.width() <= 0 or size.height() <= 0:
            size = QSize(1920, 1080)
        need_rebake = self.canvas_cache.resize(size.width(), size.height(), dpr)
        if need_rebake:
            self._release_live_buffer()
            self._update_cursor()
            if self.paths and self.ink_visible:
                self._rebake_cache(exclude_indices=getattr(self, 'selected_path_indices', None))
                self._update_scene()
        else:
            buf = getattr(self, '_live_buffer', None)
            pw = max(1, int(round(size.width() * dpr)))
            ph = max(1, int(round(size.height() * dpr)))
            if buf is not None and (
                buf.isNull()
                or buf.width() != pw
                or buf.height() != ph
                or abs(float(buf.devicePixelRatio()) - dpr) > 1e-3
            ):
                self._release_live_buffer()

    def _init_canvas_cache(self):
        self._sync_dpi_backing_store()

    def _ensure_live_buffer(self):
        if not hasattr(self, 'canvas_cache'):
            return None
        dpr = max(1.0, float(self.devicePixelRatioF()))
        w = max(1, int(self.width()))
        h = max(1, int(self.height()))
        pw = max(1, int(round(w * dpr)))
        ph = max(1, int(round(h * dpr)))
        buf = getattr(self, '_live_buffer', None)
        if (
            buf is None
            or buf.isNull()
            or buf.width() != pw
            or buf.height() != ph
            or abs(float(buf.devicePixelRatio()) - dpr) > 1e-3
        ):
            buf = QPixmap(pw, ph)
            buf.setDevicePixelRatio(dpr)
            buf.fill(Qt.GlobalColor.transparent)
            self._live_buffer = buf
            self._live_dirty_rect = QRectF()
        return buf

    def _clear_live_buffer(self):
        buf = getattr(self, '_live_buffer', None)
        if buf is None or buf.isNull():
            self._live_dirty_rect = QRectF()
            return
        dirty = getattr(self, '_live_dirty_rect', None)
        if dirty is not None and not dirty.isEmpty() and _is_finite_rect(dirty):
            pad = max(8.0, float(max(self.pen_size, self.highlighter_size)) * 1.5)
            clear_r = dirty.adjusted(-pad, -pad, pad, pad).intersected(
                QRectF(0.0, 0.0, float(self.width()), float(self.height()))
            )
            if not clear_r.isEmpty():
                p = QPainter(buf)
                try:
                    if p.isActive():
                        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                        p.fillRect(clear_r, Qt.GlobalColor.transparent)
                finally:
                    if p.isActive():
                        p.end()
        self._live_dirty_rect = QRectF()

    def _release_live_buffer(self):
        self._live_buffer = None
        self._live_buffer_valid = False
        self._live_dirty_rect = QRectF()

    def _paint_live_quad(self, s_pt, c_pt, e_pt, pen, segs=None, scale_p=1.0):
        buf = getattr(self, '_live_buffer', None)
        if buf is None or buf.isNull():
            return QRectF()
        if not (_is_finite_pt(s_pt) and _is_finite_pt(c_pt) and _is_finite_pt(e_pt)):
            return QRectF()
        if not math.isfinite(scale_p):
            scale_p = 1.0
        p = QPainter(buf)
        try:
            if not p.isActive():
                return QRectF()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if segs is not None:
                var_pen = QPen(pen.color(), 1.0, Qt.PenStyle.SolidLine, pen.capStyle(), pen.joinStyle())
                for x0, y0, x1, y1, w in segs:
                    if not (math.isfinite(x0) and math.isfinite(y0) and math.isfinite(x1) and math.isfinite(y1) and math.isfinite(w)):
                        continue
                    var_pen.setWidthF(max(1.0, min(200.0, w)))
                    p.setPen(var_pen)
                    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
            else:
                if abs(scale_p - 1.0) > 0.01:
                    use_pen = QPen(pen)
                    use_pen.setWidthF(max(1.0, min(200.0, pen.widthF() * max(0.05, min(2.0, scale_p)))))
                else:
                    use_pen = pen
                p.setPen(use_pen)
                seg_path = QPainterPath()
                seg_path.moveTo(s_pt)
                seg_path.quadTo(c_pt, e_pt)
                p.drawPath(seg_path)
        finally:
            if p.isActive():
                p.end()
        pad = max(8.0, pen.widthF() * 1.25)
        r = QRectF(
            min(s_pt.x(), c_pt.x(), e_pt.x()),
            min(s_pt.y(), c_pt.y(), e_pt.y()),
            max(s_pt.x(), c_pt.x(), e_pt.x()) - min(s_pt.x(), c_pt.x(), e_pt.x()),
            max(s_pt.y(), c_pt.y(), e_pt.y()) - min(s_pt.y(), c_pt.y(), e_pt.y()),
        ).adjusted(-pad, -pad, pad, pad)
        if getattr(self, '_live_dirty_rect', None) is None or self._live_dirty_rect.isEmpty():
            self._live_dirty_rect = r
        else:
            self._live_dirty_rect = self._live_dirty_rect.united(r)
        return r

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_dpi_backing_store()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._sync_dpi_backing_store()
        elif event.type() == QEvent.Type.WinIdChange:
            _sync_native_hwnd_props(self)
            if callable(getattr(self, '_panel_owner_callback', None)):
                self._panel_owner_callback()
        elif event.type() == QEvent.Type.WindowStateChange:
            # Never fight Win+D / shell minimize
            if self.isMinimized() and getattr(self, '_restore_timer', None) is not None:
                self._restore_timer.stop()
        super().changeEvent(event)

    def _restore_overlay_from_minimize(self):
        if (
            not self._closing
            and not self._explicit_hide
            and not self._hidden_by_visibility
            and self.ink_visible
            and self.mode != ToolMode.CURSOR
            and not self.isMinimized()
            and not self.isVisible()
        ):
            self.showNormal()
            if callable(getattr(self, '_z_order_callback', None)):
                self._z_order_callback()
            else:
                self.raise_()

    def showEvent(self, event):
        super().showEvent(event)
        self._has_been_shown = True
        _sync_native_hwnd_props(self)
        add_flags = WS_EX_LAYERED | (WS_EX_TRANSPARENT if self.is_click_through else 0)
        remove_flags = 0 if self.is_click_through else WS_EX_TRANSPARENT
        if self.is_click_through or (not self.tablet_foreground_mode and self.mode != ToolMode.SELECT):
            add_flags |= WS_EX_NOACTIVATE
        elif self.tablet_foreground_mode:
            remove_flags |= WS_EX_NOACTIVATE
        _apply_win32_exstyle(self, add_flags=add_flags, remove_flags=remove_flags, insert_after=HWND_TOPMOST)
        if callable(getattr(self, '_panel_owner_callback', None)):
            self._panel_owner_callback()
        win = self.windowHandle()
        if win:
            try:
                win.screenChanged.disconnect(self._on_screen_changed)
            except Exception:
                pass
            win.screenChanged.connect(self._on_screen_changed)

    def closeEvent(self, event):
        if event.spontaneous() and not getattr(self, '_closing', False):
            event.ignore()
            self._restore_foreground_and_noactivate()
            return
        was_closing = bool(getattr(self, '_closing', False))
        self._closing = True
        self._explicit_hide = True
        if getattr(self, '_restore_timer', None) is not None:
            self._restore_timer.stop()
        if getattr(self, '_bg_anim', None) is not None:
            self._bg_anim.stop()
        if getattr(self, '_gc_watchdog', None) is not None:
            self._gc_watchdog.stop()
        conn_screen = getattr(self, '_connected_primary_screen', None) or QApplication.primaryScreen()
        if conn_screen is not None:
            try:
                conn_screen.geometryChanged.disconnect(self._on_screens_changed)
            except Exception:
                pass
            self._connected_primary_screen = None
        app_inst = QApplication.instance()
        if app_inst is not None:
            try:
                app_inst.primaryScreenChanged.disconnect(self._on_primary_screen_changed)
            except Exception:
                pass
        self.canvas_cache.clear()
        self._release_live_buffer()
        self._spatial_cells.clear()
        self._cursor_cache.clear()
        super().closeEvent(event)
        if not was_closing and callable(getattr(self, '_unexpected_close_callback', None)):
            try:
                self._unexpected_close_callback()
            except Exception:
                pass

    def _on_screen_changed(self, screen):
        self._sync_dpi_backing_store()

    def _rebake_cache(self, exclude_indices=None, dirty_rect=None):
        if not hasattr(self, 'paths') or not self.ink_visible:
            return
        exclude_set = set(exclude_indices) if exclude_indices else set()
        if dirty_rect is not None and not dirty_rect.isEmpty():
            tile_keys = self.canvas_cache.tile_keys_for_rect(dirty_rect)
            if not tile_keys:
                return
            tw = self.canvas_cache._tile_w_log
            min_tx = min(k[0] for k in tile_keys)
            max_tx = max(k[0] for k in tile_keys)
            min_ty = min(k[1] for k in tile_keys)
            max_ty = max(k[1] for k in tile_keys)
            tile_span = QRectF(
                min_tx * tw,
                min_ty * tw,
                (max_tx - min_tx + 1) * tw,
                (max_ty - min_ty + 1) * tw,
            )
            candidates = self._query_spatial_rect(tile_span)
            self.canvas_cache.rebake_rect(
                dirty_rect, candidates, self.paths, exclude_set, self._stroke_bounds, self._draw_stroke
            )
            return
        self.canvas_cache.rebake_all(self.paths, exclude_set, self._stroke_bounds, self._draw_stroke)

    def _bake_stroke_to_cache(self, stroke):
        if not self.ink_visible or stroke['mode'] == ToolMode.ERASER:
            return
        bounds = self._stroke_bounds(stroke)
        self.canvas_cache.bake_stroke(stroke, bounds, self._draw_stroke)

    # ── Tablet & Mouse events ──

    _BARREL_SLOT1_MASK = Qt.MouseButton.RightButton
    _BARREL_SLOT2_MASK = (
        Qt.MouseButton.MiddleButton
        | Qt.MouseButton.BackButton
        | Qt.MouseButton.ForwardButton
    )
    _BARREL_ALL_MASK = _BARREL_SLOT1_MASK | _BARREL_SLOT2_MASK
    _BARREL_CONTACT_MIN_PRESSURE = 0.04
    _BARREL_HOLD_MODES = {
        'hold_eraser': ToolMode.ERASER,
        'hold_highlighter': ToolMode.HIGHLIGHTER,
        'hold_select': ToolMode.SELECT,
    }

    @classmethod
    def _barrel_slot_for_button(cls, btn):
        if btn == Qt.MouseButton.RightButton:
            return 1
        if btn in (Qt.MouseButton.MiddleButton, Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton):
            return 2
        return None

    def _reset_barrel_latches(self, include_eraser=True):
        self._tablet_slot_down = {1: False, 2: False}
        self._mouse_slot_down = {1: False, 2: False}
        self._mouse_barrel_drag_start = None
        self._mouse_barrel_dragging = False
        if include_eraser:
            self._tablet_in_eraser = False

    def _is_busy_interacting(self):
        return bool(
            self.drawing
            or getattr(self, '_tablet_active', False)
            or self.is_lassoing
            or self.selection_action in ('drag', 'rotate', 'scale')
        )

    def _trigger_barrel_slot_press(self, slot):
        action = self._stylus_button1_action if slot == 1 else self._stylus_button2_action
        if action == 'none' or not self.ink_visible or self.is_click_through:
            return False
        if self._is_busy_interacting():
            return False
        target_hold = self._BARREL_HOLD_MODES.get(action)
        if target_hold is not None:
            if getattr(self, '_tablet_in_eraser', False):
                return False
            if self._pre_barrel_mode is None:
                self._pre_barrel_mode = self.mode
            self._active_barrel_hold = slot
            self._pending_barrel_restore = False
            if self.mode != target_hold:
                self._from_barrel_button = True
                try:
                    self.set_mode(target_hold)
                finally:
                    self._from_barrel_button = False
                self._emit_mode_sync_signal(target_hold)
            return True
        if action == 'toggle_eraser':
            if getattr(self, '_tablet_in_eraser', False):
                return False
            self._pre_barrel_mode = None
            self._active_barrel_hold = None
            self._pending_barrel_restore = False
            if self.mode == ToolMode.ERASER:
                next_mode = getattr(self, '_barrel_toggle_prev', ToolMode.PEN)
                if next_mode in (ToolMode.ERASER, ToolMode.CURSOR):
                    next_mode = ToolMode.PEN
            else:
                self._barrel_toggle_prev = self.mode
                next_mode = ToolMode.ERASER
            self.set_mode(next_mode)
            self._emit_mode_sync_signal(next_mode)
        elif action == 'undo':
            self.undo()
        elif action == 'redo':
            self.redo()
        elif action == 'palette':
            self.signals.toggle_color_palette.emit()
        elif action == 'clear':
            self.clear_screen()
        return True

    def _trigger_barrel_slot_release(self, slot):
        if self._active_barrel_hold != slot or self._pre_barrel_mode is None:
            return
        if self._is_busy_interacting():
            self._pending_barrel_restore = True
            self._active_barrel_hold = None
            return
        self._restore_barrel_hold_mode()

    def _restore_barrel_hold_mode(self):
        if getattr(self, '_tablet_in_eraser', False) and self._pre_eraser_mode is not None:
            if self._pre_barrel_mode is not None:
                self._pre_eraser_mode = self._pre_barrel_mode
            self._pre_barrel_mode = None
            self._active_barrel_hold = None
            self._pending_barrel_restore = False
            return
        restore_mode = self._pre_barrel_mode
        self._pre_barrel_mode = None
        self._active_barrel_hold = None
        self._pending_barrel_restore = False
        if (
            restore_mode is not None
            and restore_mode != ToolMode.CURSOR
            and self.ink_visible
            and self.mode != ToolMode.CURSOR
            and not self._is_busy_interacting()
            and self.mode != restore_mode
        ):
            self._from_barrel_button = True
            try:
                self.set_mode(restore_mode)
            finally:
                self._from_barrel_button = False
            self._emit_mode_sync_signal(restore_mode)

    def _flush_pending_barrel_restore(self):
        if getattr(self, '_pending_barrel_restore', False) and not self._is_busy_interacting():
            self._restore_barrel_hold_mode()

    def _restore_barrel_and_eraser_modes(self):
        """Restore temporary barrel/eraser mode swaps safely after interruption."""
        self._active_barrel_hold = None
        self._pending_barrel_restore = False
        restore_eraser = self._pre_eraser_mode
        self._pre_eraser_mode = None
        restore_barrel = self._pre_barrel_mode
        self._pre_barrel_mode = None
        final_mode = restore_barrel if restore_barrel is not None else restore_eraser
        if (
            final_mode is not None
            and final_mode != ToolMode.CURSOR
            and self.ink_visible
            and self.mode != ToolMode.CURSOR
            and not self._is_busy_interacting()
            and self.mode != final_mode
        ):
            self._from_barrel_button = True
            try:
                self.set_mode(final_mode)
            finally:
                self._from_barrel_button = False
            self._emit_mode_sync_signal(final_mode)

    def _sync_tablet_barrel_state(self, effective_buttons):
        s1_now = (self._stylus_button1_action != 'none') and bool(effective_buttons & self._BARREL_SLOT1_MASK)
        s2_now = (self._stylus_button2_action != 'none') and bool(effective_buttons & self._BARREL_SLOT2_MASK)
        released = []
        pressed = []
        if self._tablet_slot_down[1] and not s1_now:
            self._tablet_slot_down[1] = False
            released.append(1)
        if self._tablet_slot_down[2] and not s2_now:
            self._tablet_slot_down[2] = False
            released.append(2)
        if s1_now and not self._tablet_slot_down[1]:
            self._tablet_slot_down[1] = True
            pressed.append(1)
        if s2_now and not self._tablet_slot_down[2]:
            self._tablet_slot_down[2] = True
            pressed.append(2)
        for slot in released:
            self._trigger_barrel_slot_release(slot)
        for slot in pressed:
            self._trigger_barrel_slot_press(slot)
        return bool(released or pressed or s1_now or s2_now)

    def _finish_tablet_active_interaction(self, source_event=None, restore_modes=False):
        """Commit any active stroke, erase, lasso, or selection transform at the last valid point."""
        mods = source_event.modifiers() if source_event is not None else Qt.KeyboardModifier.NoModifier
        last_pos = (
            getattr(self, '_last_select_tablet_pos', None)
            or getattr(self, '_lasso_last_pos', None)
            or getattr(self, 'last_point', None)
            or getattr(self, 'shape_start', None)
            or QPointF(0.0, 0.0)
        )
        if not _is_finite_pt(last_pos):
            last_pos = QPointF(0.0, 0.0)

        class _SynthReleaseEvent:
            __slots__ = ('_pos', '_mods')

            def __init__(self, pos, m):
                self._pos = pos
                self._mods = m

            def position(self):
                return self._pos

            def modifiers(self):
                return self._mods

            def button(self):
                return Qt.MouseButton.LeftButton

            def buttons(self):
                return Qt.MouseButton.NoButton

        if self.mode == ToolMode.ERASER and self.drawing:
            self._finish_erase_action()
            self.drawing = False
            self.last_erase_pos = None
            self.update()
        elif (
            (self.drawing and (self.current_path is not None or self.mode == ToolMode.SHAPE))
            or (self.mode == ToolMode.SELECT and (self.is_lassoing or self.selection_action in ('drag', 'rotate', 'scale')))
        ):
            self.mouseReleaseEvent(_SynthReleaseEvent(QPointF(last_pos), mods))

        self._tablet_active = False
        self._tablet_pressure = 1.0
        if restore_modes:
            self._restore_barrel_and_eraser_modes()
        else:
            self._flush_pending_barrel_restore()

    def tabletEvent(self, event):
        """Handle pen tablet input, stylus barrel buttons, pressure, and eraser-end detection.
        Accepts handled events to prevent Qt from synthesizing duplicate mouse events."""
        if not self.ink_visible or self.is_click_through:
            event.ignore()
            return

        evt_type = event.type()

        # Clear latch and commit any active stroke/selection/barrel swap on proximity exit
        if evt_type == QEvent.Type.TabletLeaveProximity:
            if (
                self.drawing
                or self._tablet_active
                or self.is_lassoing
                or self.selection_action in ('drag', 'rotate', 'scale')
                or getattr(self, '_pre_eraser_mode', None) is not None
                or getattr(self, '_pre_barrel_mode', None) is not None
            ):
                self._finish_tablet_active_interaction(event, restore_modes=True)
            self._tablet_active = False
            self._tablet_pressure = 1.0
            self._reset_barrel_latches()
            event.accept()
            return

        if evt_type in (QEvent.Type.TabletPress, QEvent.Type.TabletMove) and not _is_finite_pt(event.position()):
            event.ignore()
            return

        # Eraser-end auto-switch: flip stylus -> eraser, flip back -> restore previous tool & sync toolbar
        is_eraser = False
        try:
            pointer_type = event.pointerType()
            pointer_name = getattr(pointer_type, 'name', None)
            pointer_val = getattr(pointer_type, 'value', pointer_type)
            is_eraser = (pointer_name == 'Eraser' or pointer_val == 8)
            self._tablet_in_eraser = bool(is_eraser)
            if is_eraser:
                if self.mode != ToolMode.ERASER and not self.drawing:
                    self._pre_eraser_mode = self.mode
                    self._from_tablet_eraser = True
                    try:
                        self.set_mode(ToolMode.ERASER)
                    finally:
                        self._from_tablet_eraser = False
                    self._emit_mode_sync_signal(ToolMode.ERASER)
                elif self._pre_eraser_mode is None and self._pre_barrel_mode is not None and self.mode == ToolMode.ERASER:
                    self._pre_eraser_mode = self.mode
            elif self._pre_eraser_mode is not None and not self.drawing:
                restore_mode = self._pre_eraser_mode
                self._pre_eraser_mode = None
                self._from_tablet_eraser = bool(self._pre_barrel_mode is not None)
                try:
                    self.set_mode(restore_mode)
                finally:
                    self._from_tablet_eraser = False
                self._emit_mode_sync_signal(restore_mode)
        except Exception as exc:
            if not self._tablet_err_logged:
                self._tablet_err_logged = True
                _logger.debug("Tablet pointerType inspection unavailable: %s", exc)

        cur_buttons = event.buttons()
        evt_btn = event.button()
        if evt_type == QEvent.Type.TabletPress:
            effective_buttons = cur_buttons | (evt_btn & self._BARREL_ALL_MASK)
        elif evt_type == QEvent.Type.TabletRelease:
            effective_buttons = cur_buttons & ~evt_btn
        else:
            effective_buttons = cur_buttons

        barrel_handled = self._sync_tablet_barrel_state(effective_buttons)
        is_unhandled_hover_barrel = (
            not barrel_handled
            and not self._tablet_active
            and (
                bool(effective_buttons & self._BARREL_ALL_MASK)
                or (evt_type == QEvent.Type.TabletRelease and self._barrel_slot_for_button(evt_btn) is not None)
            )
        )
        if is_unhandled_hover_barrel:
            event.ignore()
            return

        raw_p = float(event.pressure())
        safe_p = raw_p if math.isfinite(raw_p) else (1.0 if self._tablet_active else 0.0)

        diag_cb = getattr(self, '_input_diag_callback', None)
        if diag_cb is not None:
            try:
                tname = getattr(evt_type, 'name', str(evt_type))
                bname = getattr(evt_btn, 'name', str(evt_btn))
                bs_val = int(getattr(cur_buttons, 'value', cur_buttons))
                diag_cb(
                    f"TAB {tname} ptr={'E' if is_eraser else 'P'} btn={bname} "
                    f"btns={bs_val:#x} p={safe_p:.2f} mode={self.mode} "
                    f"active={int(self._tablet_active)} hold={self._active_barrel_hold}"
                )
            except Exception:
                pass

        if evt_type == QEvent.Type.TabletPress:
            barrel_slot = self._barrel_slot_for_button(evt_btn)
            slot_action = (
                (self._stylus_button1_action if barrel_slot == 1 else self._stylus_button2_action)
                if barrel_slot is not None else 'none'
            )
            # Windows Ink sets POINTER_FLAG_SECONDBUTTON (RightButton) without LeftButton on barrel+tip contact.
            barrel_hold_contact = (
                barrel_slot is not None
                and not self._tablet_active
                and safe_p >= self._BARREL_CONTACT_MIN_PRESSURE
                and (
                    self._active_barrel_hold == barrel_slot
                    or (is_eraser and self.mode == ToolMode.ERASER and slot_action in self._BARREL_HOLD_MODES)
                )
            )
            is_tap_barrel = (slot_action != 'none' and slot_action not in self._BARREL_HOLD_MODES)
            if barrel_slot is not None and not barrel_hold_contact and (
                self._tablet_active or is_tap_barrel or not (cur_buttons & Qt.MouseButton.LeftButton)
            ):
                event.accept()
                return
            self._tablet_pressure = max(0.05, min(1.0, safe_p))
            self._tablet_active = True
            self.mousePressEvent(event)
        elif evt_type == QEvent.Type.TabletMove:
            if getattr(self, '_tablet_active', False):
                if safe_p <= 0.0 and not (cur_buttons & Qt.MouseButton.LeftButton):
                    self._finish_tablet_active_interaction(event)
                else:
                    self._tablet_pressure = max(0.05, min(1.0, safe_p))
                    self.mouseMoveEvent(event)
            elif (
                safe_p >= self._BARREL_CONTACT_MIN_PRESSURE
                and (
                    (
                        self._active_barrel_hold == 1
                        and bool(effective_buttons & self._BARREL_SLOT1_MASK)
                    )
                    or (
                        self._active_barrel_hold == 2
                        and bool(effective_buttons & self._BARREL_SLOT2_MASK)
                    )
                    or (
                        is_eraser
                        and self.mode == ToolMode.ERASER
                        and bool(effective_buttons & self._BARREL_ALL_MASK)
                    )
                    or (
                        (self._active_barrel_hold is not None or self._pre_eraser_mode is not None)
                        and bool(cur_buttons & Qt.MouseButton.LeftButton)
                    )
                )
            ):
                self._tablet_pressure = max(0.05, min(1.0, safe_p))
                self._tablet_active = True
                self.mousePressEvent(event)
            else:
                if barrel_handled or is_eraser:
                    event.accept()
                else:
                    event.ignore()
                return
        elif evt_type == QEvent.Type.TabletRelease:
            if (
                self._tablet_active
                and self._barrel_slot_for_button(evt_btn) is not None
                and ((cur_buttons & Qt.MouseButton.LeftButton) or safe_p >= self._BARREL_CONTACT_MIN_PRESSURE)
            ):
                event.accept()
                return
            if not self._tablet_active:
                event.accept()
                return
            if safe_p > 0.0:
                self._tablet_pressure = max(0.05, min(1.0, safe_p))
            if _is_finite_pt(event.position()):
                self.mouseReleaseEvent(event)   # commit stroke BEFORE clearing flag
            else:
                self._finish_tablet_active_interaction(event)
            self._tablet_active = False
            self._tablet_pressure = 1.0
            self._flush_pending_barrel_restore()

        event.accept()  # Prevent synthetic mouse event duplication

    def leaveEvent(self, event):
        if not self._is_busy_interacting():
            if getattr(self, '_active_barrel_hold', None) is not None:
                self._restore_barrel_hold_mode()
            self._reset_barrel_latches(include_eraser=False)
        super().leaveEvent(event)

    def focusOutEvent(self, event):
        self._finish_erase_action()
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self._reset_barrel_latches()
        self.current_path = None
        self.current_pen = None
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._clear_live_buffer()
        self._live_buffer_valid = False
        self._cancel_selection_interaction()
        self._restore_barrel_and_eraser_modes()
        super().focusOutEvent(event)

    def hideEvent(self, event):
        self._finish_erase_action()
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self._reset_barrel_latches()
        self.current_pen = None
        self._live_segs = []
        self._live_last_mid = None
        self._release_live_buffer()
        self._cancel_selection_interaction()
        self._restore_barrel_and_eraser_modes()
        if (
            self.ink_visible
            and self.mode != ToolMode.CURSOR
            and not self.isMinimized()
            and not getattr(self, '_explicit_hide', False)
            and not getattr(self, '_hidden_by_visibility', False)
            and not getattr(self, '_closing', False)
        ):
            self._restore_timer.start()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        if not self.ink_visible:
            return
        if not _is_finite_pt(event.position()):
            event.ignore()
            return
        if isinstance(event, QMouseEvent) and not self.is_click_through:
            diag_cb = getattr(self, '_input_diag_callback', None)
            if diag_cb is not None:
                try:
                    bname = getattr(event.button(), 'name', str(event.button()))
                    bs_val = int(getattr(event.buttons(), 'value', event.buttons()))
                    diag_cb(f"MSE PRESS btn={bname} btns={bs_val:#x} mode={self.mode} tab_act={int(self._tablet_active)}")
                except Exception:
                    pass
            if getattr(self, '_tablet_active', False):
                event.accept()
                return
            slot = self._barrel_slot_for_button(event.button())
            if slot is not None and (self._stylus_button1_action if slot == 1 else self._stylus_button2_action) != 'none':
                if not self._mouse_slot_down[slot]:
                    self._mouse_slot_down[slot] = True
                    self._trigger_barrel_slot_press(slot)
                    if self._active_barrel_hold == slot:
                        self._mouse_barrel_drag_start = QPointF(event.position())
                        self._mouse_barrel_dragging = False
                event.accept()
                return
        if (event.button() == Qt.MouseButton.LeftButton or (not isinstance(event, QMouseEvent) and getattr(self, '_tablet_active', False))) and not self.is_click_through:
            if hasattr(self, 'signals') and hasattr(self.signals, 'dismiss_transient_flyouts'):
                self.signals.dismiss_transient_flyouts.emit()
            if self.mode == ToolMode.SELECT:
                self._capture_external_foreground()
                self._enable_select_focus()
                if callable(getattr(self, '_z_order_callback', None)):
                    self._z_order_callback()
                self.selection_action = None
                self._selection_drag_cache = None
                self._selection_drag_delta = QPointF()
                self._selection_active_transform = None
                self.selection_additive = bool(
                    event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                )

                pos = event.position()
                self._last_select_tablet_pos = QPointF(pos)
                # 1. Handle clicking handles on an existing selection (Delete / Rotate prioritized over corner 1 / side 4)
                if self.selected_path_indices and self.master_obb:
                    rot_center, del_center = self._get_selection_handles(self.master_obb)
                    d_rot = math.hypot(pos.x() - rot_center.x(), pos.y() - rot_center.y()) if not rot_center.isNull() else 1e9
                    d_del = math.hypot(pos.x() - del_center.x(), pos.y() - del_center.y()) if not del_center.isNull() else 1e9

                    HANDLE_RADIUS = 14.0
                    min_dist = min(d_rot, d_del)
                    if min_dist <= HANDLE_RADIUS:
                        if min_dist == d_del:
                            dirty = self._selection_dirty_rect()
                            self._delete_paths(self.selected_path_indices)
                            self.selected_path_indices.clear()
                            self.master_obb = None
                            self._invalidate_spatial_grid()
                            self._rebake_cache(dirty_rect=dirty)
                            self._update_scene()
                            self._restore_noactivate_if_needed()
                            event.accept()
                            return
                        else:
                            self.selection_action = 'rotate'
                            self.selection_start_pos = pos
                            self.selection_start_master_obb = QPolygonF(self.master_obb)
                            self.selection_start_states = self._capture_selection_states(
                                self.selected_path_indices
                            )
                            center = QPointF(
                                (self.master_obb.at(0).x() + self.master_obb.at(2).x()) * 0.5,
                                (self.master_obb.at(0).y() + self.master_obb.at(2).y()) * 0.5,
                            )
                            self.selection_start_center = center
                            self.selection_rotation_start_angle = math.atan2(pos.y() - center.y(), pos.x() - center.x())
                            dirty = self._selection_dirty_rect()
                            self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
                            event.accept()
                            return

                    CORNER_RADIUS = 10.0
                    SIDE_HIT = 7.0
                    corner_distances = [
                        math.hypot(pos.x() - self.master_obb.at(i).x(),
                                   pos.y() - self.master_obb.at(i).y())
                        for i in range(4)
                    ]
                    nearest_corner = min(range(4), key=corner_distances.__getitem__)
                    if corner_distances[nearest_corner] <= CORNER_RADIUS:
                        self._begin_selection_scale(event, nearest_corner)
                        return

                    side_segments = (
                        (self.master_obb.at(0), self.master_obb.at(1), 4),
                        (self.master_obb.at(1), self.master_obb.at(2), 5),
                        (self.master_obb.at(2), self.master_obb.at(3), 6),
                        (self.master_obb.at(3), self.master_obb.at(0), 7),
                    )
                    nearest_side = min(
                        side_segments,
                        key=lambda segment: self._distance_to_segment(pos, segment[0], segment[1]),
                    )
                    if self._distance_to_segment(pos, nearest_side[0], nearest_side[1]) <= SIDE_HIT:
                        self._begin_selection_scale(event, nearest_side[2])
                        return

                # 2. Check if clicked inside existing selection bounding box (non-additive drag)
                if not self.selection_additive and self.master_obb and self.master_obb.containsPoint(pos, Qt.FillRule.WindingFill):
                    self.selection_action = 'drag'
                    self.selection_start_pos = pos
                    self.selection_start_master_obb = QPolygonF(self.master_obb)
                    self.selection_start_states = self._capture_selection_states(
                        self.selected_path_indices
                    )
                    dirty = self._selection_dirty_rect()
                    self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
                    self._prepare_selection_drag_cache()
                    event.accept()
                    return

                # 3. O(1) spatial hash query + analytical capsule hit-test
                clicked_idx = -1
                candidates = sorted(self._query_spatial_point(pos, 14.0), reverse=True)
                for i in candidates:
                    if 0 <= i < len(self.paths) and self._stroke_hit_test(self.paths[i], pos, 10.0):
                        clicked_idx = i
                        break

                if clicked_idx != -1:
                    prev_sel = list(self.selected_path_indices)
                    if self.selection_additive:
                        if clicked_idx in self.selected_path_indices:
                            self.selected_path_indices.remove(clicked_idx)
                        else:
                            self.selected_path_indices.append(clicked_idx)
                            self.selected_path_indices.sort()
                    else:
                        self.selected_path_indices = [clicked_idx]

                    self._recalculate_master_obb()
                    changed_indices = set(prev_sel) ^ set(self.selected_path_indices)
                    dirty = QRectF()
                    for ci in changed_indices:
                        if ci < len(self.paths):
                            dirty = dirty.united(self._stroke_bounds(self.paths[ci]))
                    if dirty.isEmpty() and self.master_obb:
                        dirty = self.master_obb.boundingRect().adjusted(-40, -40, 40, 40)

                    if self.selected_path_indices and (not self.selection_additive or clicked_idx in self.selected_path_indices):
                        self.selection_action = 'drag'
                        self.selection_start_pos = pos
                        self.selection_start_master_obb = QPolygonF(self.master_obb) if self.master_obb else None
                        self.selection_start_states = self._capture_selection_states(
                            self.selected_path_indices
                        )
                    self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
                    if self.selection_action == 'drag':
                        self._prepare_selection_drag_cache()
                    self._update_scene()
                    event.accept()
                    return

                # Fallback: if Shift+clicked inside OBB on empty space, allow dragging existing selection
                if self.selection_additive and self.master_obb and self.master_obb.containsPoint(pos, Qt.FillRule.WindingFill):
                    self.selection_action = 'drag'
                    self.selection_start_pos = pos
                    self.selection_start_master_obb = QPolygonF(self.master_obb)
                    self.selection_start_states = self._capture_selection_states(
                        self.selected_path_indices
                    )
                    dirty = self._selection_dirty_rect()
                    self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
                    self._prepare_selection_drag_cache()
                    event.accept()
                    return

                # 4. Clicked empty space -> deselect previous and start lasso selection
                prev_sel = list(self.selected_path_indices)
                if not self.selection_additive:
                    self.selected_path_indices.clear()
                    self.master_obb = None
                    if prev_sel:
                        dirty = QRectF()
                        for ci in prev_sel:
                            if ci < len(self.paths):
                                dirty = dirty.united(self._stroke_bounds(self.paths[ci]))
                        self._rebake_cache(dirty_rect=dirty)
                self.is_lassoing = True
                self.lasso_path = QPainterPath()
                self.lasso_path.moveTo(pos)
                self._lasso_last_pos = pos
                self._update_scene()
                event.accept()
                return

            self._begin_drawing_at(event.position())

    def _begin_drawing_at(self, pos):
        self.drawing = True
        self.current_pen = self._get_current_pen()
        self.raw_points = [pos]
        self.raw_pressures = [self._tablet_pressure]
        self._live_segs = []
        self._live_min_p = self._tablet_pressure
        self._live_max_p = self._tablet_pressure
        self._live_buf_is_uniform = True
        self._live_buffer_valid = False
        self.shape_start = pos
        self.last_erase_pos = pos
        if self.mode == ToolMode.ERASER:
            self._active_erase_snapshot = list(self.paths)
            self._active_erase_removed = []
            self._erase_at(pos)
        elif self.mode == ToolMode.SHAPE:
            self.current_path = QPainterPath()
            self.current_path.moveTo(pos)
            self.last_point = pos
        else:
            self.current_path = QPainterPath()
            self.current_path.moveTo(pos)
            self.last_point = pos
            self.last_mid_point = pos
            self._live_last_mid = pos
            if self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER):
                buf = self._ensure_live_buffer()
                self._clear_live_buffer()
                is_opaque_pen = (self.current_pen is None or self.current_pen.color().alpha() == 255)
                self._live_buffer_valid = (buf is not None) and (self.mode == ToolMode.HIGHLIGHTER or is_opaque_pen)

    def mouseMoveEvent(self, event):
        if not self.ink_visible:
            return
        if not _is_finite_pt(event.position()):
            return
        barrel_mouse_drag = False
        if (
            not (event.buttons() & Qt.MouseButton.LeftButton)
            and not getattr(self, '_tablet_active', False)
            and not self.is_click_through
        ):
            held = getattr(self, '_active_barrel_hold', None)
            held_mask = self._BARREL_SLOT1_MASK if held == 1 else (self._BARREL_SLOT2_MASK if held == 2 else None)
            if held_mask is not None and self._mouse_slot_down.get(held) and (event.buttons() & held_mask):
                start_pos = self._mouse_barrel_drag_start
                if start_pos is not None and not self._mouse_barrel_dragging:
                    if math.hypot(event.position().x() - start_pos.x(), event.position().y() - start_pos.y()) >= 3.0:
                        self._mouse_barrel_dragging = True
                        if self.mode == ToolMode.SELECT:
                            if hasattr(self, 'signals') and hasattr(self.signals, 'dismiss_transient_flyouts'):
                                self.signals.dismiss_transient_flyouts.emit()
                            self.selection_additive = bool(
                                event.modifiers() & Qt.KeyboardModifier.ShiftModifier
                            )
                            self.is_lassoing = True
                            self.lasso_path = QPainterPath()
                            self.lasso_path.moveTo(start_pos)
                            self._lasso_last_pos = start_pos
                        else:
                            self._begin_drawing_at(start_pos)
                barrel_mouse_drag = bool(self._mouse_barrel_dragging)
        if ((event.buttons() & Qt.MouseButton.LeftButton) or getattr(self, '_tablet_active', False) or barrel_mouse_drag) and not self.is_click_through:
            if self.mode == ToolMode.SELECT:
                self._last_select_tablet_pos = QPointF(event.position())
                if self.is_lassoing and self.lasso_path is not None:
                    old_rect = self.lasso_path.boundingRect()
                    cur_pos = event.position()
                    last_pos = getattr(self, '_lasso_last_pos', None)
                    if last_pos is not None:
                        dx = cur_pos.x() - last_pos.x()
                        dy = cur_pos.y() - last_pos.y()
                        if (dx * dx + dy * dy) < 2.25:
                            return
                    self.lasso_path.lineTo(cur_pos)
                    self._lasso_last_pos = cur_pos
                    dirty = old_rect.united(self.lasso_path.boundingRect()).adjusted(-12.0, -12.0, 12.0, 12.0)
                    self._update_scene(dirty.toRect())
                    return

                if self.selection_action == 'drag' and self.selected_path_indices:
                    delta = event.position() - self.selection_start_pos
                    transform = QTransform().translate(delta.x(), delta.y())
                    self._selection_active_transform = transform
                    old_dirty = self._selection_dirty_rect()
                    if getattr(self, '_selection_drag_cache', None) is not None:
                        self._selection_drag_delta = QPointF(delta)
                    else:
                        for state in self.selection_start_states:
                            idx = state['index']
                            if idx < len(self.paths):
                                stroke = self.paths[idx]
                                stroke['path'] = transform.map(state['path'])
                                stroke['obb'] = transform.map(state['obb'])
                                stroke['bounds'] = None
                                if state.get('points') is not None:
                                    stroke['points'] = [transform.map(pt) for pt in state['points']]
                    self.master_obb = transform.map(self.selection_start_master_obb)
                    dirty = old_dirty.united(self._selection_dirty_rect())
                    self._update_scene(dirty.toRect())
                elif self.selection_action == 'rotate' and self.selected_path_indices:
                    center = self.selection_start_center
                    current_angle = math.atan2(event.position().y() - center.y(), event.position().x() - center.x())
                    angle_diff = math.degrees(current_angle - self.selection_rotation_start_angle)
                    if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                        angle_diff = round(angle_diff / 15.0) * 15.0

                    transform = QTransform().translate(center.x(), center.y()).rotate(angle_diff).translate(-center.x(), -center.y())
                    self._selection_active_transform = transform
                    old_dirty = self._selection_dirty_rect()
                    for state in self.selection_start_states:
                        idx = state['index']
                        if idx < len(self.paths):
                            stroke = self.paths[idx]
                            stroke['path'] = transform.map(state['path'])
                            stroke['obb'] = transform.map(state['obb'])
                            stroke['bounds'] = None
                            if state.get('points') is not None:
                                stroke['points'] = [transform.map(pt) for pt in state['points']]
                    self.master_obb = transform.map(self.selection_start_master_obb)
                    dirty = old_dirty.united(self._selection_dirty_rect())
                    self._update_scene(dirty.toRect())
                elif self.selection_action == 'scale' and self.selected_path_indices:
                    if self.selection_resize_pending:
                        if math.hypot(
                            event.position().x() - self.selection_start_pos.x(),
                            event.position().y() - self.selection_start_pos.y()
                        ) < 6.0:
                            return
                        self.selection_resize_pending = False
                    start_obb = self.selection_start_master_obb
                    if start_obb is not None and start_obb.size() >= 4:
                        tl = start_obb.at(0)
                        tr = start_obb.at(1)
                        bl = start_obb.at(3)
                        width = max(1.0, math.hypot(tr.x() - tl.x(), tr.y() - tl.y()))
                        height = max(1.0, math.hypot(bl.x() - tl.x(), bl.y() - tl.y()))
                        angle = math.degrees(math.atan2(tr.y() - tl.y(), tr.x() - tl.x()))
                        u_right = QPointF(math.cos(math.radians(angle)), math.sin(math.radians(angle)))
                        u_down = QPointF(-u_right.y(), u_right.x())
                        active_corner = getattr(self, 'selection_scale_handle', 2)
                        if active_corner < 4:
                            anchor = start_obb.at((active_corner + 2) % 4)
                        elif active_corner == 4:
                            anchor = QPointF(
                                (start_obb.at(2).x() + start_obb.at(3).x()) * 0.5,
                                (start_obb.at(2).y() + start_obb.at(3).y()) * 0.5,
                            )
                        elif active_corner == 5:
                            anchor = QPointF(
                                (start_obb.at(0).x() + start_obb.at(3).x()) * 0.5,
                                (start_obb.at(0).y() + start_obb.at(3).y()) * 0.5,
                            )
                        elif active_corner == 6:
                            anchor = QPointF(
                                (start_obb.at(0).x() + start_obb.at(1).x()) * 0.5,
                                (start_obb.at(0).y() + start_obb.at(1).y()) * 0.5,
                            )
                        else:
                            anchor = QPointF(
                                (start_obb.at(1).x() + start_obb.at(2).x()) * 0.5,
                                (start_obb.at(1).y() + start_obb.at(2).y()) * 0.5,
                            )
                        from_anchor = event.position() - anchor
                        projected_x = from_anchor.x() * u_right.x() + from_anchor.y() * u_right.y()
                        projected_y = from_anchor.x() * u_down.x() + from_anchor.y() * u_down.y()
                        x_sign = 1 if active_corner in (1, 2, 5) else -1
                        y_sign = 1 if active_corner in (2, 3, 6) else -1
                        mods = event.modifiers() | QApplication.queryKeyboardModifiers() | QApplication.queryKeyboardModifiers()
                        shift_held = bool(mods & Qt.KeyboardModifier.ShiftModifier)
                        scale_x, scale_y, ink_w, ink_h = self._clamp_selection_scale(
                            x_sign * projected_x / width,
                            y_sign * projected_y / height,
                            width, height, active_corner, shift_held,
                        )

                        transform = QTransform().translate(anchor.x(), anchor.y()) \
                                                .rotate(angle) \
                                                .scale(scale_x, scale_y) \
                                                .rotate(-angle) \
                                                .translate(-anchor.x(), -anchor.y())
                        self._selection_active_transform = transform

                        old_dirty = self._selection_dirty_rect()
                        scale_widths = bool(getattr(self, 'scale_stroke_width', False)) ^ bool(mods & Qt.KeyboardModifier.AltModifier)
                        if ink_w >= 1e-3 and ink_h >= 1e-3:
                            scale_factor = math.sqrt(abs(scale_x * scale_y))
                        elif ink_w >= 1e-3:
                            scale_factor = abs(scale_x)
                        elif ink_h >= 1e-3:
                            scale_factor = abs(scale_y)
                        else:
                            scale_factor = 1.0
                        max_half_w = 0.0
                        for state in self.selection_start_states:
                            idx = state['index']
                            if idx < len(self.paths):
                                stroke = self.paths[idx]
                                mapped_path = transform.map(state['path'])
                                mapped_obb = transform.map(state['obb'])
                                # Refit orthogonal AABB if non-uniform scaling sheared a rotated OBB
                                if mapped_obb.size() >= 4 and abs(scale_x - scale_y) > 1e-4:
                                    t0, t1, t3 = mapped_obb.at(0), mapped_obb.at(1), mapped_obb.at(3)
                                    w_e = math.hypot(t1.x() - t0.x(), t1.y() - t0.y())
                                    h_e = math.hypot(t3.x() - t0.x(), t3.y() - t0.y())
                                    if w_e >= 1e-3 and h_e >= 1e-3:
                                        dot = ((t1.x() - t0.x()) * (t3.x() - t0.x()) + (t1.y() - t0.y()) * (t3.y() - t0.y())) / (w_e * h_e)
                                        if abs(dot) > 1e-4:
                                            mapped_obb = QPolygonF(mapped_path.boundingRect())
                                stroke['path'] = mapped_path
                                stroke['obb'] = mapped_obb
                                stroke['bounds'] = None
                                if state.get('points') is not None:
                                    stroke['points'] = [transform.map(pt) for pt in state['points']]
                                if scale_widths:
                                    base_u = state.get('unclamped_width', state.get('pen_width', stroke['pen'].widthF()))
                                    raw_u = max(1e-4, min(1e6, base_u * scale_factor))
                                    stroke['unclamped_width'] = raw_u
                                    stroke['pen'].setWidthF(max(1.0, min(200.0, raw_u)))
                                else:
                                    self._restore_stroke_width_state(
                                        stroke,
                                        state.get('pen_width', stroke['pen'].widthF()),
                                        state.get('raw_unclamped_width'),
                                    )
                                max_half_w = max(max_half_w, stroke['pen'].widthF() * 0.5)
                        start_raw = getattr(self, '_selection_start_raw_obb', None)
                        if start_raw is not None and start_raw.size() >= 4:
                            scaled_raw = transform.map(start_raw)
                            self._selection_raw_obb = scaled_raw
                            self.master_obb = self._expand_obb_to_handle_frame(scaled_raw, half_w=max_half_w, min_dim=28.0)
                        else:
                            self.master_obb = self._expand_obb_to_handle_frame(
                                transform.map(self.selection_start_master_obb), half_w=0.0, min_dim=28.0
                            )
                        dirty = old_dirty.united(self._selection_dirty_rect())
                        self._update_scene(dirty.toRect())
                return

            if self.drawing and self.mode == ToolMode.ERASER:
                self._ensure_backing_store_current()
                cur_pos = event.position()
                last_pos = getattr(self, 'last_erase_pos', None) or cur_pos
                self._erase_between(last_pos, cur_pos)
                self.last_erase_pos = cur_pos
            elif self.drawing and self.mode == ToolMode.SHAPE:
                self._ensure_backing_store_current()
                old_rect = self.current_path.boundingRect() if self.current_path else QRectF(self.shape_start, self.shape_start)

                shift_held = bool((event.modifiers() | QApplication.queryKeyboardModifiers()) & Qt.KeyboardModifier.ShiftModifier)
                self.current_path = self._build_shape_path(self.shape_start, event.position(), self.current_shape, shift_held)

                new_rect = self.current_path.boundingRect()
                update_rect = old_rect.united(new_rect)

                padding = max(24.0, self.current_pen.widthF() * 2.0)
                update_rect.adjust(-padding, -padding, padding, padding)
                self._update_scene(update_rect.toRect())
                self.last_point = event.position()
            elif self.drawing and self.current_path:
                self._ensure_backing_store_current()
                cur_pos = event.position()
                dx = cur_pos.x() - self.last_point.x()
                dy = cur_pos.y() - self.last_point.y()
                cur_p = self._tablet_pressure
                prev_p = self.raw_pressures[-1] if self.raw_pressures else cur_p
                if (dx * dx + dy * dy) < 4.0:
                    if len(self.raw_points) <= 1 and abs(cur_p - prev_p) >= 0.08 and self.raw_pressures:
                        self.raw_pressures[0] = cur_p
                        self._live_min_p = cur_p
                        self._live_max_p = cur_p
                    return

                prev_ctrl = self.last_point
                prev_raw = self.raw_points[-1] if self.raw_points else prev_ctrl
                self.raw_points.append(cur_pos)
                self.raw_pressures.append(cur_p)
                self._live_min_p = min(getattr(self, '_live_min_p', cur_p), cur_p)
                self._live_max_p = max(getattr(self, '_live_max_p', cur_p), cur_p)
                is_variable = (self._live_max_p - self._live_min_p) > 0.01
                became_variable = is_variable and getattr(self, '_live_buf_is_uniform', True)
                if became_variable:
                    self._live_buf_is_uniform = False

                mid_point = (prev_ctrl + cur_pos) * 0.5
                self.current_path.quadTo(prev_ctrl, mid_point)

                # O(1) incremental live segment precomputation + incremental rasterization into _live_buffer
                s_pt = self._live_last_mid
                pen = self.current_pen or self._get_current_pen()
                base_w = pen.widthF()
                new_segs = None
                if self.mode == ToolMode.PEN and s_pt is not None:
                    p_s = (self.raw_pressures[-3] + prev_p) * 0.5 if len(self.raw_pressures) >= 3 else prev_p
                    p_e = (prev_p + cur_p) * 0.5
                    new_segs = self._eval_quad_segments(
                        s_pt.x(), s_pt.y(), prev_ctrl.x(), prev_ctrl.y(), mid_point.x(), mid_point.y(),
                        p_s, p_e, base_w,
                    )
                    self._live_segs.extend(new_segs)

                self.last_point = cur_pos
                padding = max(24.0, base_w * 2.0)

                if getattr(self, '_live_buffer_valid', False) and s_pt is not None and self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER):
                    if became_variable and self.mode == ToolMode.PEN:
                        self._clear_live_buffer()
                        self._paint_live_quad(self.raw_points[0], prev_ctrl, mid_point, pen, segs=self._live_segs)
                        path_rect = self.current_path.boundingRect().adjusted(-padding, -padding, padding, padding)
                        self._live_dirty_rect = self._live_dirty_rect.united(path_rect)
                    elif self.mode == ToolMode.PEN and is_variable and new_segs is not None:
                        self._paint_live_quad(s_pt, prev_ctrl, mid_point, pen, segs=new_segs)
                    else:
                        scale_p = self._live_min_p if self.mode == ToolMode.PEN else 1.0
                        self._paint_live_quad(s_pt, prev_ctrl, mid_point, pen, scale_p=scale_p)

                update_rect = QRectF(prev_raw, cur_pos).normalized()
                if s_pt is not None:
                    update_rect = update_rect.united(QRectF(s_pt, mid_point).normalized())
                    update_rect = update_rect.united(QRectF(s_pt, prev_ctrl).normalized())
                update_rect = update_rect.united(QRectF(mid_point, cur_pos).normalized())
                if became_variable:
                    update_rect = update_rect.united(self.current_path.boundingRect())
                self.last_mid_point = mid_point
                self._live_last_mid = mid_point

                update_rect.adjust(-padding, -padding, padding, padding)
                self._update_scene(update_rect.toRect())

    def mouseReleaseEvent(self, event):
        if not _is_finite_pt(event.position()):
            self._finish_tablet_active_interaction(event)
            self.drawing = False
            self._tablet_active = False
            self._tablet_pressure = 1.0
            self._mouse_barrel_drag_start = None
            self._mouse_barrel_dragging = False
            event.accept()
            return
        barrel_commit_slot = None
        if (
            isinstance(event, QMouseEvent)
            and not self.is_click_through
        ):
            diag_cb = getattr(self, '_input_diag_callback', None)
            if diag_cb is not None:
                try:
                    bname = getattr(event.button(), 'name', str(event.button()))
                    bs_val = int(getattr(event.buttons(), 'value', event.buttons()))
                    diag_cb(f"MSE REL btn={bname} btns={bs_val:#x} mode={self.mode} bdrag={int(self._mouse_barrel_dragging)}")
                except Exception:
                    pass
            slot = self._barrel_slot_for_button(event.button())
            if slot is not None and self._mouse_slot_down.get(slot):
                self._mouse_slot_down[slot] = False
                if self._mouse_barrel_dragging and self._active_barrel_hold == slot:
                    self._mouse_barrel_dragging = False
                    self._mouse_barrel_drag_start = None
                    barrel_commit_slot = slot
                else:
                    self._mouse_barrel_drag_start = None
                    self._trigger_barrel_slot_release(slot)
                    event.accept()
                    return
            elif getattr(self, '_tablet_active', False):
                event.accept()
                return
        if (
            event.button() == Qt.MouseButton.LeftButton
            or barrel_commit_slot is not None
            or (not isinstance(event, QMouseEvent) and getattr(self, '_tablet_active', False))
        ):
            if self.mode == ToolMode.SELECT:
                if self.is_lassoing and self.lasso_path is not None:
                    old_lasso_rect = self.lasso_path.boundingRect()
                    self.lasso_path.lineTo(event.position())
                    self.lasso_path.closeSubpath()

                    previous_selection = set(self.selected_path_indices)
                    lasso_rect = self.lasso_path.boundingRect()
                    candidates = sorted(self._query_spatial_rect(lasso_rect))
                    selected_by_lasso = [
                        i for i in candidates
                        if i < len(self.paths) and self._path_fully_contained(self.lasso_path, self.paths[i])
                    ]

                    if self.selection_additive:
                        self.selected_path_indices = sorted(previous_selection.union(selected_by_lasso))
                    else:
                        self.selected_path_indices = selected_by_lasso

                    self._recalculate_master_obb()
                    self.is_lassoing = False
                    self.lasso_path = None
                    self._lasso_last_pos = None

                    changed_indices = previous_selection ^ set(self.selected_path_indices)
                    dirty = old_lasso_rect.united(lasso_rect)
                    for ci in changed_indices:
                        if ci < len(self.paths):
                            dirty = dirty.united(self._stroke_bounds(self.paths[ci]))
                    if changed_indices:
                        self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty)
                    self._update_scene(dirty.toAlignedRect().adjusted(-20, -20, 20, 20))

                if self.selection_action in ('drag', 'rotate', 'scale'):
                    if self.selection_action == 'drag':
                        self._apply_selection_drag_delta()
                    self._record_selection_transform()
                    self._recalculate_master_obb()
                    self._invalidate_spatial_grid()
                    for idx in self.selected_path_indices:
                        if idx < len(self.paths):
                            s = self.paths[idx]
                            s['bounds'] = None
                            if 'hit_path' in s:
                                s['hit_path'] = None
                    self._update_scene()
                self._selection_drag_cache = None
                self._selection_drag_delta = QPointF()
                self._last_select_tablet_pos = None
                self._selection_start_raw_obb = None
                self.selection_action = None
                self._selection_active_transform = None
                self.selection_resize_pending = False
                self.selection_scale_handle = 2
                self._selection_ink_span = None
                self.selection_start_states.clear()
                if not self.selected_path_indices:
                    self._restore_noactivate_if_needed()
                if barrel_commit_slot is not None:
                    self._trigger_barrel_slot_release(barrel_commit_slot)
                elif not getattr(self, '_tablet_active', False):
                    self._flush_pending_barrel_restore()
                return

            if self.mode == ToolMode.ERASER:
                self._finish_erase_action()
                self.drawing = False
                self.last_erase_pos = None

            while QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
            self._update_cursor()
            if self.drawing and self.current_path:
                self._ensure_backing_store_current()
                if self.mode == ToolMode.SHAPE:
                    brect = self.current_path.boundingRect()
                    if self.current_path.isEmpty() or self.current_path.elementCount() <= 1 or (brect.width() < 2.0 and brect.height() < 2.0):
                        self.current_path = None
                        self.current_pen = None
                        self.raw_points = []
                        self.raw_pressures = []
                        self._live_segs = []
                        self._live_last_mid = None
                        self.drawing = False
                        self._update_scene()
                        return

                s_pt = getattr(self, '_live_last_mid', None)
                prev_ctrl = self.last_point
                end_pt = None
                prev_p = self.raw_pressures[-1] if self.raw_pressures else self._tablet_pressure
                rel_p = self._tablet_pressure
                if self.mode != ToolMode.SHAPE:
                    rel_pos = event.position()
                    if self.last_point is not None:
                        if len(self.raw_points) >= 2:
                            end_pt = (
                                rel_pos
                                if math.hypot(rel_pos.x() - self.last_point.x(), rel_pos.y() - self.last_point.y()) >= 0.5
                                else self.last_point
                            )
                            self.current_path.quadTo(self.last_point, end_pt)
                            self.raw_points.append(end_pt)
                            self.raw_pressures.append(rel_p)
                        else:
                            end_pt = rel_pos
                            self.current_path.lineTo(rel_pos)
                            self.raw_points.append(rel_pos)
                            self.raw_pressures.append(rel_p)
                    elif len(self.raw_points) == 1:
                        end_pt = rel_pos
                        self.current_path.lineTo(rel_pos)
                        self.raw_points.append(rel_pos)
                        self.raw_pressures.append(rel_p)

                    self._live_min_p = min(getattr(self, '_live_min_p', rel_p), rel_p)
                    self._live_max_p = max(getattr(self, '_live_max_p', rel_p), rel_p)

                popped_oldest = False
                evicted_bounds = QRectF()
                evicted_was_visible = False
                if len(self.paths) >= self.MAX_STROKES:
                    evicted_was_visible = (self.paths[0].get('mode') != ToolMode.ERASER)
                    if evicted_was_visible:
                        evicted_bounds = self._stroke_bounds(self.paths[0])
                    evicted_stroke = self.paths.pop(0)
                    popped_oldest = True
                    self.selected_path_indices = [
                        idx - 1 for idx in self.selected_path_indices if idx > 0
                    ]
                    self._prune_undo_refs(evicted_stroke, evicted_index=0)
                    self._spatial_evict_front(evicted_bounds)

                obb = QPolygonF(self.current_path.boundingRect())
                pen = self.current_pen or self._get_current_pen()
                stroke = {
                    'path': self.current_path,
                    'pen': pen,
                    'mode': self.mode,
                    'obb': obb,
                }
                if self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER) and self.raw_pressures:
                    stroke['points'] = list(self.raw_points)
                    stroke['pressures'] = list(self.raw_pressures)
                bounds = self._stroke_bounds(stroke)
                if popped_oldest and evicted_was_visible and not evicted_bounds.isEmpty():
                    self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=evicted_bounds)
                self.paths.append(stroke)
                self._record_undo({'type': 'add', 'strokes': [stroke]})
                self._spatial_add_index(len(self.paths) - 1, bounds)

                if (
                    getattr(self, '_live_buffer_valid', False)
                    and getattr(self, '_live_buffer', None) is not None
                    and self.ink_visible
                    and self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER)
                    and len(self.raw_points) >= 3
                    and s_pt is not None
                    and prev_ctrl is not None
                    and end_pt is not None
                ):
                    is_var = (self._live_max_p - self._live_min_p) > 0.01
                    if self.mode == ToolMode.PEN and is_var:
                        tail_p_s = (
                            (self.raw_pressures[-3] + prev_p) * 0.5
                            if len(self.raw_pressures) >= 3 else prev_p
                        )
                        tail_segs = self._eval_quad_segments(
                            s_pt.x(), s_pt.y(),
                            prev_ctrl.x(), prev_ctrl.y(),
                            end_pt.x(), end_pt.y(),
                            tail_p_s, rel_p, pen.widthF(),
                        )
                        self._live_segs.extend(tail_segs)
                        if getattr(self, '_live_buf_is_uniform', True):
                            self._clear_live_buffer()
                            self._paint_live_quad(self.raw_points[0], prev_ctrl, end_pt, pen, segs=self._live_segs)
                            self._live_dirty_rect = self._live_dirty_rect.united(bounds)
                        else:
                            self._paint_live_quad(s_pt, prev_ctrl, end_pt, pen, segs=tail_segs)
                    else:
                        scale_p = self._live_min_p if self.mode == ToolMode.PEN else 1.0
                        self._paint_live_quad(s_pt, prev_ctrl, end_pt, pen, scale_p=scale_p)
                    self.canvas_cache.bake_from_live_buffer(
                        bounds,
                        self._live_buffer,
                        opacity=0.38 if stroke['mode'] == ToolMode.HIGHLIGHTER else 1.0,
                    )
                else:
                    self._bake_stroke_to_cache(stroke)
                update_dirty = (
                    bounds.united(evicted_bounds)
                    if popped_oldest and evicted_was_visible and not evicted_bounds.isEmpty()
                    else bounds
                )
                self._update_scene(update_dirty.toAlignedRect().adjusted(-12, -12, 12, 12))

                self._clear_live_buffer()
                self._live_buffer_valid = False
                self.current_path = None
                self.current_pen = None
            self.raw_points = []
            self.raw_pressures = []
            self._live_segs = []
            self._live_last_mid = None
            self._live_buffer_valid = False
            self.drawing = False
            self.current_pen = None
            if barrel_commit_slot is not None:
                self._trigger_barrel_slot_release(barrel_commit_slot)
            elif not getattr(self, '_tablet_active', False):
                self._flush_pending_barrel_restore()

    # ── Eraser & Undo ──

    MAX_CLEAR_UNDOS = 10

    def _erase_at(self, pos):
        self._erase_between(pos, pos)

    def _record_undo(self, action):
        self.undo_history.append(action)
        if action.get('type') == 'clear':
            clear_indices = [i for i, a in enumerate(self.undo_history) if a.get('type') == 'clear']
            while len(clear_indices) > self.MAX_CLEAR_UNDOS:
                drop_idx = clear_indices.pop(0)
                self.undo_history.pop(drop_idx)
                clear_indices = [i - 1 for i in clear_indices]
        if len(self.undo_history) > self.MAX_UNDO_STEPS:
            self.undo_history.pop(0)
        self.redo_history.clear()

    def _prune_undo_refs(self, evicted_stroke, evicted_index=None):
        """Remove undo/redo history entries referencing an evicted stroke and shift saved indices."""
        def _shift_idx(idx):
            if evicted_index is not None and isinstance(idx, int) and idx > evicted_index:
                return idx - 1
            return idx

        def _prune_list(history_list):
            pruned = []
            for action in history_list:
                atype = action.get('type')
                if atype == 'add':
                    remaining = []
                    for item in action['strokes']:
                        if isinstance(item, tuple):
                            idx, s = item[0], item[1]
                            if s is not evicted_stroke:
                                remaining.append((_shift_idx(idx), s))
                        else:
                            if item is not evicted_stroke:
                                remaining.append(item)
                    if remaining:
                        action['strokes'] = remaining
                        pruned.append(action)
                elif atype == 'delete':
                    remaining = [(_shift_idx(idx), s) for idx, s in action['strokes'] if s is not evicted_stroke]
                    if remaining:
                        action['strokes'] = remaining
                        pruned.append(action)
                elif atype == 'clear':
                    remaining = [s for s in action['strokes'] if s is not evicted_stroke]
                    if remaining:
                        action['strokes'] = remaining
                        pruned.append(action)
                elif atype == 'transform':
                    if 'deltas' in action:
                        rem_d = [item for item in action['deltas'] if item.get('object') is not evicted_stroke]
                        if rem_d:
                            action['deltas'] = rem_d
                            pruned.append(action)
                    elif 'states' in action:
                        remaining = [item for item in action['states'] if item.get('object') is not evicted_stroke]
                        if remaining:
                            action['states'] = remaining
                            pruned.append(action)
                elif atype == 'recolor':
                    remaining = [item for item in action['items'] if item.get('object') is not evicted_stroke]
                    if remaining:
                        action['items'] = remaining
                        pruned.append(action)
                else:
                    pruned.append(action)
            return pruned

        self.undo_history = _prune_list(self.undo_history)
        self.redo_history = _prune_list(self.redo_history)

    def _finish_erase_action(self):
        snapshot = self._active_erase_snapshot
        removed = self._active_erase_removed
        if snapshot is not None and removed:
            snap_index = {id(candidate): i for i, candidate in enumerate(snapshot)}
            indexed = []
            for stroke in removed:
                index = snap_index.get(id(stroke))
                if index is not None:
                    indexed.append((index, stroke))
            if indexed:
                self._record_undo({'type': 'delete', 'strokes': indexed})
        self._active_erase_snapshot = None
        self._active_erase_removed = []

    def _delete_paths(self, indices):
        valid_indices = sorted({idx for idx in indices if 0 <= idx < len(self.paths)})
        removed = [(idx, self.paths[idx]) for idx in valid_indices]
        for idx in reversed(valid_indices):
            self.paths.pop(idx)
        if removed:
            self._invalidate_spatial_grid()
            self._record_undo({'type': 'delete', 'strokes': removed})
        return bool(removed)

    @staticmethod
    def _segment_to_segment_dist_sq(ax, ay, bx, by, cx, cy, dx, dy):
        """Exact squared Euclidean distance between 2D segments AB and CD without allocations."""
        ux, uy = bx - ax, by - ay
        vx, vy = dx - cx, dy - cy
        wx, wy = ax - cx, ay - cy
        a = ux * ux + uy * uy
        b = ux * vx + uy * vy
        c = vx * vx + vy * vy
        if c <= 1e-8:
            if a <= 1e-8:
                return wx * wx + wy * wy
            t_ab = max(0.0, min(1.0, ((cx - ax) * ux + (cy - ay) * uy) / a))
            px = ax + t_ab * ux - cx
            py = ay + t_ab * uy - cy
            return px * px + py * py
        if a <= 1e-8:
            t_cd = max(0.0, min(1.0, ((ax - cx) * vx + (ay - cy) * vy) / c))
            px = cx + t_cd * vx - ax
            py = cy + t_cd * vy - ay
            return px * px + py * py
        d = ux * wx + uy * wy
        e = vx * wx + vy * wy
        D = a * c - b * b
        sN, sD = D, D
        tN, tD = D, D
        if D < 1e-8:
            sN = 0.0
            sD = 1.0
            tN = e
            tD = c
        else:
            sN = b * e - c * d
            tN = a * e - b * d
            if sN < 0.0:
                sN = 0.0
                tN = e
                tD = c
            elif sN > sD:
                sN = sD
                tN = e + b
                tD = c
        if tN < 0.0:
            tN = 0.0
            if -d < 0.0:
                sN = 0.0
            elif -d > a:
                sN = sD
            else:
                sN = -d
                sD = a
        elif tN > tD:
            tN = tD
            if (-d + b) < 0.0:
                sN = 0.0
            elif (-d + b) > a:
                sN = sD
            else:
                sN = -d + b
                sD = a
        sc = 0.0 if abs(sN) < 1e-9 else sN / sD
        tc = 0.0 if abs(tN) < 1e-9 else tN / tD
        px = wx + sc * ux - tc * vx
        py = wy + sc * uy - tc * vy
        return px * px + py * py

    def _erase_between(self, p1, p2):
        radius = float(self.eraser_size) * 0.5
        pad = radius + 4.0
        p1x, p1y = p1.x(), p1.y()
        p2x, p2y = p2.x(), p2.y()
        min_x = (p1x if p1x < p2x else p2x) - pad
        min_y = (p1y if p1y < p2y else p2y) - pad
        max_x = (p1x if p1x > p2x else p2x) + pad
        max_y = (p1y if p1y > p2y else p2y) + pad
        sweep_rect = QRectF(min_x, min_y, max_x - min_x, max_y - min_y)

        candidates = sorted(self._query_spatial_rect(sweep_rect), reverse=True)
        if not candidates:
            return

        stroked_sweep = None
        sweep_path = None
        dirty_rect = QRectF()
        removed = False

        for i in candidates:
            if i >= len(self._paths):
                continue
            item = self._paths[i]
            s_bounds = self._stroke_bounds(item)
            if not s_bounds.adjusted(-radius, -radius, radius, radius).intersects(sweep_rect):
                continue

            pen_w = item.get('pen', QPen()).widthF()
            raw_pts = item.get('points')
            hit = False
            if raw_pts:
                pts = self._eval_curve_polyline(raw_pts)
                thresh = radius + pen_w * 0.5 + 3.0
                thresh_sq = thresh * thresh
                if len(pts) == 1:
                    pt0 = pts[0]
                    hit = self._segment_to_segment_dist_sq(p1x, p1y, p2x, p2y, pt0.x(), pt0.y(), pt0.x(), pt0.y()) <= thresh_sq
                else:
                    prev = pts[0]
                    ax, ay = prev.x(), prev.y()
                    for k in range(1, len(pts)):
                        cur = pts[k]
                        bx, by = cur.x(), cur.y()
                        smin_x = (ax if ax < bx else bx) - thresh
                        smax_x = (ax if ax > bx else bx) + thresh
                        if smax_x >= min_x and smin_x <= max_x:
                            smin_y = (ay if ay < by else by) - thresh
                            smax_y = (ay if ay > by else by) + thresh
                            if smax_y >= min_y and smin_y <= max_y:
                                if self._segment_to_segment_dist_sq(p1x, p1y, p2x, p2y, ax, ay, bx, by) <= thresh_sq:
                                    hit = True
                                    break
                        ax, ay = bx, by
            else:
                if stroked_sweep is None:
                    sweep_path = QPainterPath()
                    sweep_path.moveTo(p1)
                    sweep_path.lineTo(p2)
                    stroker = QPainterPathStroker()
                    stroker.setWidth(max(2.0, radius * 2.0))
                    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
                    stroked_sweep = stroker.createStroke(sweep_path)
                p = item['path']
                # Outline-only check so erasing inside an unfilled shape never deletes its outer frame
                p_stroker = QPainterPathStroker()
                p_stroker.setWidth(max(12.0, pen_w + 8.0))
                p_stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
                hit = p_stroker.createStroke(p).intersects(stroked_sweep)

            if hit:
                removed_stroke = self.paths.pop(i)
                dirty_rect = dirty_rect.united(s_bounds)
                if self._active_erase_snapshot is not None:
                    self._active_erase_removed.append(removed_stroke)
                removed = True
                self.selected_path_indices = [
                    (idx - 1 if idx > i else idx)
                    for idx in self.selected_path_indices
                    if idx != i
                ]

        if removed:
            self._invalidate_spatial_grid()
            self._recalculate_master_obb()
            self.raw_points = []
            self.raw_pressures = []
            self._live_segs = []
            self._live_last_mid = None
            self._clear_live_buffer()
            self._live_buffer_valid = False
            self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty_rect)
            self._update_scene(dirty_rect.toAlignedRect().adjusted(-12, -12, 12, 12))

    # ── Painting ──

    def paintEvent(self, event):
        self._ensure_backing_store_current()
        region = event.region()
        clip_region = region if region.rectCount() > 1 else None
        self._paint_surface(self, event.rect(), QPoint(0, 0), self.canvas_cache, clip_region=clip_region)

    def _paint_surface(self, surface, clip_rect, origin, tile_cache, clip_region=None):
        if clip_rect is None or not _is_finite_rect(QRectF(clip_rect)):
            return
        painter = QPainter(surface)
        try:
            if painter.isActive():
                self._paint_surface_impl(painter, clip_rect, origin, tile_cache, clip_region)
        finally:
            if painter.isActive():
                painter.end()

    def _paint_surface_impl(self, painter, clip_rect, origin, tile_cache, clip_region=None):
        if not self.ink_visible:
            if clip_region is not None:
                painter.setClipRegion(clip_region)
            painter.fillRect(clip_rect, QColor(0, 0, 0, 2))
            return

        if clip_region is not None:
            painter.setClipRegion(clip_region)
        else:
            painter.setClipRect(clip_rect)

        if getattr(self, '_current_bg_color', None) and self._current_bg_color.alpha() > 0:
            painter.fillRect(clip_rect, self._current_bg_color)
        else:
            painter.fillRect(clip_rect, QColor(0, 0, 0, 2))

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Blit overlapping 256x256 tiles only (O(dirty tiles) instant blit)
        if tile_cache:
            tile_cache.blit(painter, clip_rect)

        ox, oy = origin.x(), origin.y()
        if ox or oy:
            painter.translate(-ox, -oy)
        scene_clip = clip_rect.translated(ox, oy)

        # 2. Draw selected paths overlapping dirty region (excluded from tile cache during selection)
        if self.mode == ToolMode.SELECT and self.selected_path_indices:
            clip_f = QRectF(scene_clip)
            drag_cache = (
                getattr(self, '_selection_drag_cache', None)
                if self.selection_action == 'drag'
                else None
            )
            if drag_cache is not None:
                pm, orig_pt, log_rect = drag_cache
                delta = getattr(self, '_selection_drag_delta', QPointF())
                if log_rect.translated(delta).intersects(clip_f):
                    painter.drawPixmap(orig_pt + delta, pm)
            else:
                for idx in self.selected_path_indices:
                    if idx < len(self.paths):
                        p = self.paths[idx]
                        if self._stroke_bounds(p).intersects(clip_f):
                            self._draw_stroke(painter, p['path'], p['pen'], p['mode'],
                                              p.get('points'), p.get('pressures'))

        # 3. Draw live active stroke (O(1) dirty-rect segment filtering for variable pressure PEN)
        if self.drawing and self.current_path:
            pen = self.current_pen or self._get_current_pen()
            if (
                self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER)
                and self.raw_points
                and len(self.raw_points) <= 2
                and math.hypot(self.raw_points[-1].x() - self.raw_points[0].x(), self.raw_points[-1].y() - self.raw_points[0].y()) < 0.5
            ):
                painter.setOpacity(0.38 if self.mode == ToolMode.HIGHLIGHTER else 1.0)
                dot_pen = QPen(pen)
                if self.mode == ToolMode.PEN and self.raw_pressures:
                    dot_pen.setWidthF(max(1.0, pen.widthF() * max(0.05, self.raw_pressures[0])))
                painter.setPen(dot_pen)
                painter.drawPoint(self.raw_points[0])
                painter.setOpacity(1.0)
            elif (
                self.mode in (ToolMode.PEN, ToolMode.HIGHLIGHTER)
                and getattr(self, '_live_buffer_valid', False)
                and getattr(self, '_live_buffer', None) is not None
            ):
                live_buf = self._live_buffer
                buf_dpr = max(1.0, float(live_buf.devicePixelRatio()))
                buf_rect = QRectF(0.0, 0.0, live_buf.width() / buf_dpr, live_buf.height() / buf_dpr)
                blit_log = QRectF(scene_clip).intersected(buf_rect)
                live_mid = getattr(self, '_live_last_mid', None)
                has_tip = (
                    live_mid is not None
                    and self.last_point is not None
                    and live_mid != self.last_point
                )
                is_translucent = (self.mode == ToolMode.HIGHLIGHTER or pen.color().alpha() < 255)
                if is_translucent:
                    saved_tip = None
                    tip_px = QRect()
                    if has_tip:
                        tip_pad = max(12.0, pen.widthF() + 6.0)
                        tip_log = QRectF(live_mid, self.last_point).normalized().adjusted(
                            -tip_pad, -tip_pad, tip_pad, tip_pad
                        ).intersected(buf_rect)
                        if not tip_log.isEmpty():
                            tip_px = QRect(
                                math.floor(tip_log.x() * buf_dpr),
                                math.floor(tip_log.y() * buf_dpr),
                                math.ceil(tip_log.right() * buf_dpr) - math.floor(tip_log.x() * buf_dpr),
                                math.ceil(tip_log.bottom() * buf_dpr) - math.floor(tip_log.y() * buf_dpr),
                            ).intersected(live_buf.rect())
                            if not tip_px.isEmpty():
                                saved_tip = live_buf.copy(tip_px)
                                tp = QPainter(live_buf)
                                try:
                                    if tp.isActive():
                                        tp.setRenderHint(QPainter.RenderHint.Antialiasing)
                                        tp.setPen(pen)
                                        tp.drawLine(live_mid, self.last_point)
                                finally:
                                    if tp.isActive():
                                        tp.end()
                    if not blit_log.isEmpty():
                        src_f = QRectF(
                            blit_log.x() * buf_dpr, blit_log.y() * buf_dpr,
                            blit_log.width() * buf_dpr, blit_log.height() * buf_dpr,
                        )
                        painter.setOpacity(0.38 if self.mode == ToolMode.HIGHLIGHTER else 1.0)
                        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                        painter.drawPixmap(blit_log, live_buf, src_f)
                        painter.setOpacity(1.0)
                    if saved_tip is not None:
                        dst_log = QRectF(
                            tip_px.x() / buf_dpr,
                            tip_px.y() / buf_dpr,
                            tip_px.width() / buf_dpr,
                            tip_px.height() / buf_dpr,
                        )
                        src_tip = QRectF(0.0, 0.0, float(saved_tip.width()), float(saved_tip.height()))
                        rp = QPainter(live_buf)
                        try:
                            if rp.isActive():
                                rp.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                                rp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                                rp.drawPixmap(dst_log, saved_tip, src_tip)
                        finally:
                            if rp.isActive():
                                rp.end()
                else:
                    if not blit_log.isEmpty():
                        src_f = QRectF(
                            blit_log.x() * buf_dpr, blit_log.y() * buf_dpr,
                            blit_log.width() * buf_dpr, blit_log.height() * buf_dpr,
                        )
                        painter.setOpacity(1.0)
                        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                        painter.drawPixmap(blit_log, live_buf, src_f)
                    if has_tip:
                        if (getattr(self, '_live_max_p', 1.0) - getattr(self, '_live_min_p', 1.0)) > 0.01:
                            p_prev = (
                                (self.raw_pressures[-2] + self.raw_pressures[-1]) * 0.5
                                if len(self.raw_pressures) >= 2 else self._tablet_pressure
                            )
                            var_pen = QPen(pen.color(), 1.0, Qt.PenStyle.SolidLine, pen.capStyle(), pen.joinStyle())
                            for x1, y1, x2, y2, w in self._eval_quad_segments(
                                live_mid.x(), live_mid.y(),
                                self.last_point.x(), self.last_point.y(),
                                self.last_point.x(), self.last_point.y(),
                                p_prev, self._tablet_pressure, pen.widthF(),
                            ):
                                var_pen.setWidthF(w)
                                painter.setPen(var_pen)
                                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
                        else:
                            if self.raw_pressures and abs(self.raw_pressures[0] - 1.0) > 0.01:
                                flat_pen = QPen(pen)
                                flat_pen.setWidthF(max(1.0, pen.widthF() * max(0.05, self.raw_pressures[0])))
                                painter.setPen(flat_pen)
                            else:
                                painter.setPen(pen)
                            painter.drawLine(live_mid, self.last_point)
            elif (
                self.mode == ToolMode.PEN
                and getattr(self, '_live_segs', None)
                and (getattr(self, '_live_max_p', 1.0) - getattr(self, '_live_min_p', 1.0)) > 0.01
            ):
                painter.setOpacity(1.0)
                pad = max(12.0, pen.widthF() * 0.5 + 4.0)
                c_left = scene_clip.left() - pad
                c_right = scene_clip.right() + pad
                c_top = scene_clip.top() - pad
                c_bottom = scene_clip.bottom() + pad
                var_pen = QPen(pen.color(), 1.0, Qt.PenStyle.SolidLine, pen.capStyle(), pen.joinStyle())
                for x1, y1, x2, y2, w in getattr(self, '_live_segs', ()):
                    if (x1 < c_left and x2 < c_left) or (x1 > c_right and x2 > c_right):
                        continue
                    if (y1 < c_top and y2 < c_top) or (y1 > c_bottom and y2 > c_bottom):
                        continue
                    var_pen.setWidthF(w)
                    painter.setPen(var_pen)
                    painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
                live_mid = getattr(self, '_live_last_mid', None)
                if live_mid is not None and self.last_point is not None:
                    p_prev = (
                        (self.raw_pressures[-2] + self.raw_pressures[-1]) * 0.5
                        if len(self.raw_pressures) >= 2 else self._tablet_pressure
                    )
                    for x1, y1, x2, y2, w in self._eval_quad_segments(
                        live_mid.x(), live_mid.y(),
                        self.last_point.x(), self.last_point.y(),
                        self.last_point.x(), self.last_point.y(),
                        p_prev, self._tablet_pressure, pen.widthF(),
                    ):
                        var_pen.setWidthF(w)
                        painter.setPen(var_pen)
                        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            elif self.mode == ToolMode.SHAPE:
                self._draw_stroke(painter, self.current_path, pen, self.mode)
            else:
                painter.setOpacity(0.38 if self.mode == ToolMode.HIGHLIGHTER else 1.0)
                if self.mode == ToolMode.PEN and self.raw_pressures and abs(self.raw_pressures[0] - 1.0) > 0.01:
                    flat_pen = QPen(pen)
                    flat_pen.setWidthF(max(1.0, pen.widthF() * max(0.05, self.raw_pressures[0])))
                    painter.setPen(flat_pen)
                else:
                    painter.setPen(pen)
                painter.drawPath(self.current_path)
                painter.setOpacity(1.0)

        painter.setOpacity(1.0)
        if self.mode == ToolMode.SELECT:
            if self.is_lassoing and self.lasso_path is not None:
                painter.setPen(QPen(QColor(0, 122, 255), 2, Qt.PenStyle.DashLine))
                painter.setBrush(QColor(0, 122, 255, 30))
                painter.drawPath(self.lasso_path)
                
            elif self.selected_path_indices and self.master_obb:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                

                master_obb = self.master_obb
                
                # Keep the selection feedback flat and 2D: outline only, no filled plane.
                pen = QPen(QColor(0, 122, 255), 2, Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPolygon(master_obb)
                
                # Draw 4 corner resize handles
                painter.setBrush(QColor(255, 255, 255))
                painter.setPen(QPen(QColor(0, 122, 255), 1.5))
                handle_size = 8
                for i in range(min(4, master_obb.size())):
                    pt = master_obb.at(i)
                    painter.drawRect(QRectF(pt.x() - handle_size/2, pt.y() - handle_size/2, handle_size, handle_size))

                for first, second in ((0, 1), (1, 2), (2, 3), (3, 0)):
                    midpoint = QPointF(
                        (master_obb.at(first).x() + master_obb.at(second).x()) / 2,
                        (master_obb.at(first).y() + master_obb.at(second).y()) / 2,
                    )
                    painter.drawRect(QRectF(
                        midpoint.x() - handle_size / 2,
                        midpoint.y() - handle_size / 2,
                        handle_size,
                        handle_size,
                    ))
                    
                # Draw rotation and delete handles. Resize is performed directly
                # from the corners and sides of the selection outline.
                rot_center, del_center = self._get_selection_handles(master_obb)
                
                if not rot_center.isNull():
                    # Draw stick
                    top_center = QPointF((master_obb.at(0).x() + master_obb.at(1).x()) / 2, (master_obb.at(0).y() + master_obb.at(1).y()) / 2)
                    painter.setPen(QPen(QColor(0, 122, 255), 1.5))
                    painter.drawLine(top_center, rot_center)
                
                # Draw rot handle circle
                painter.setBrush(QColor(255, 255, 255))
                painter.drawEllipse(rot_center, 10, 10)
                
                # Draw rotate icon inside
                painter.setPen(QPen(QColor(0, 122, 255), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawArc(QRectF(rot_center.x()-5, rot_center.y()-5, 10, 10), 45 * 16, 270 * 16)
                painter.drawLine(QPointF(rot_center.x()+5, rot_center.y()), QPointF(rot_center.x()+5, rot_center.y()-3))
                painter.drawLine(QPointF(rot_center.x()+5, rot_center.y()), QPointF(rot_center.x()+8, rot_center.y()))
                
                # Draw delete handle circle
                if not del_center.isNull():
                    painter.setPen(QPen(QColor(220, 50, 50), 1.5))
                    painter.setBrush(QColor(255, 255, 255))
                    painter.drawEllipse(del_center, 10, 10)
                    
                    # Draw X inside
                    painter.drawLine(QPointF(del_center.x() - 4, del_center.y() - 4), QPointF(del_center.x() + 4, del_center.y() + 4))
                    painter.drawLine(QPointF(del_center.x() - 4, del_center.y() + 4), QPointF(del_center.x() + 4, del_center.y() - 4))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.mode == ToolMode.SELECT:
                if self.is_lassoing or self.selection_action in ('drag', 'rotate', 'scale'):
                    self._cancel_selection_interaction()
                    if not self.selected_path_indices:
                        self._restore_noactivate_if_needed()
                    self._flush_pending_barrel_restore()
                    return
                if self.selected_path_indices:
                    dirty = QRectF()
                    for idx in self.selected_path_indices:
                        if idx < len(self.paths):
                            dirty = dirty.united(self._stroke_bounds(self.paths[idx]))
                    self.selected_path_indices.clear()
                    self._recalculate_master_obb()
                    self._rebake_cache(dirty_rect=dirty if not dirty.isEmpty() else None)
                    self._update_scene()
                    self._restore_noactivate_if_needed()
                    return
        if event.key() == Qt.Key.Key_Delete or event.key() == Qt.Key.Key_Backspace:
            if self.mode == ToolMode.SELECT and self.selected_path_indices:
                dirty = self._selection_dirty_rect()
                self._cancel_selection_interaction()
                self._delete_paths(self.selected_path_indices)
                self.selected_path_indices.clear()
                self._recalculate_master_obb()
                self._rebake_cache(dirty_rect=dirty if not dirty.isEmpty() else None)
                self._update_scene()
                self._restore_noactivate_if_needed()
                return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_Z:
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.redo()
                else:
                    self.undo()
                return
            elif event.key() == Qt.Key.Key_Y:
                self.redo()
                return
        super().keyPressEvent(event)

    # ── Actions ──

    def clear_screen(self):
        self._finish_erase_action()
        self._cancel_selection_interaction()
        if self.paths:
            self._record_undo({'type': 'clear', 'strokes': list(self.paths)})
        self.paths.clear()
        self._invalidate_spatial_grid()
        self.canvas_cache.clear()
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._clear_live_buffer()
        self._live_buffer_valid = False
        self.current_path = None
        self.current_pen = None
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self.is_lassoing = False
        self.lasso_path = None
        self._lasso_last_pos = None
        self.selected_path_indices.clear()
        self._recalculate_master_obb()
        self._update_scene()

    def _apply_undo_redo_finish(self, dirty_rect, full_rebake=False):
        self._invalidate_spatial_grid()
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._clear_live_buffer()
        self._live_buffer_valid = False
        if self.selected_path_indices:
            for idx in self.selected_path_indices:
                if 0 <= idx < len(self._paths):
                    dirty_rect = dirty_rect.united(self._stroke_bounds(self._paths[idx]))
        self.selected_path_indices.clear()
        self._recalculate_master_obb()
        if not self.paths:
            self.canvas_cache.clear()
            self._update_scene()
        elif full_rebake or dirty_rect.isEmpty():
            self._rebake_cache(exclude_indices=self.selected_path_indices)
            self._update_scene()
        else:
            self._rebake_cache(exclude_indices=self.selected_path_indices, dirty_rect=dirty_rect)
            self._update_scene(dirty_rect.toAlignedRect().adjusted(-12, -12, 12, 12))
        self._restore_noactivate_if_needed()
        self._flush_pending_barrel_restore()

    def undo(self):
        self._finish_erase_action()
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self.current_path = None
        self.current_pen = None
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._clear_live_buffer()
        self._live_buffer_valid = False
        self._cancel_selection_interaction()
        self.is_lassoing = False
        self.lasso_path = None
        if self.undo_history:
            action = self.undo_history.pop()
            dirty = QRectF()
            full_rebake = False
            id_map = {id(s): i for i, s in enumerate(self.paths)}
            atype = action['type']
            if atype == 'add':
                indexed = []
                for stroke in action['strokes']:
                    idx = id_map.get(id(stroke))
                    if idx is not None:
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        indexed.append((idx, stroke))
                for idx, _s in sorted(indexed, reverse=True):
                    self.paths.pop(idx)
                self.redo_history.append({'type': 'add', 'strokes': indexed})
            elif atype == 'delete':
                for index, stroke in sorted(action['strokes']):
                    if id(stroke) not in id_map:
                        self.paths.insert(min(index, len(self.paths)), stroke)
                        id_map[id(stroke)] = index
                        dirty = dirty.united(self._stroke_bounds(stroke))
                self.redo_history.append({'type': 'delete', 'strokes': list(action['strokes'])})
            elif atype == 'clear':
                self.redo_history.append({'type': 'clear', 'strokes': list(self.paths)})
                self.paths = list(action['strokes'])
                full_rebake = True
            elif atype == 'transform':
                if 'deltas' in action:
                    self.redo_history.append({'type': 'transform', 'deltas': list(action['deltas'])})
                    for d in action['deltas']:
                        stroke = d['object']
                        if id(stroke) not in id_map:
                            continue
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        inv = d['inverse']
                        stroke['path'] = inv.map(stroke['path'])
                        stroke['obb'] = inv.map(stroke['obb'])
                        if stroke.get('points') is not None:
                            stroke['points'] = [inv.map(pt) for pt in stroke['points']]
                        self._restore_stroke_width_state(stroke, d['old_width'], d.get('old_unclamped'))
                        stroke['bounds'] = None
                        stroke['hit_path'] = None
                        dirty = dirty.united(self._stroke_bounds(stroke))
                else:
                    self.redo_history.append({'type': 'transform', 'states': list(action['states'])})
                    for item in action['states']:
                        stroke = item['object']
                        if id(stroke) not in id_map:
                            continue
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        before = item['before']
                        stroke['path'] = QPainterPath(before['path'])
                        stroke['obb'] = QPolygonF(before['obb'])
                        if before.get('points') is None:
                            stroke.pop('points', None)
                        else:
                            stroke['points'] = [QPointF(pt) for pt in before['points']]
                        self._restore_stroke_width_state(stroke, before['pen_width'], before.get('raw_unclamped_width'))
                        stroke['bounds'] = None
                        stroke['hit_path'] = None
                        dirty = dirty.united(self._stroke_bounds(stroke))
            elif atype == 'recolor':
                self.redo_history.append({'type': 'recolor', 'items': list(action['items'])})
                for item in action['items']:
                    stroke = item['object']
                    if id(stroke) in id_map:
                        stroke['pen'].setColor(QColor(item['before']))
                        dirty = dirty.united(self._stroke_bounds(stroke))
            self._apply_undo_redo_finish(dirty, full_rebake=full_rebake)

    def redo(self):
        self._finish_erase_action()
        self.drawing = False
        self._tablet_active = False
        self._tablet_pressure = 1.0
        self.current_path = None
        self.current_pen = None
        self.raw_points = []
        self.raw_pressures = []
        self._live_segs = []
        self._live_last_mid = None
        self._clear_live_buffer()
        self._live_buffer_valid = False
        self._cancel_selection_interaction()
        self.is_lassoing = False
        self.lasso_path = None
        if self.redo_history:
            action = self.redo_history.pop()
            dirty = QRectF()
            full_rebake = False
            id_map = {id(s): i for i, s in enumerate(self.paths)}
            atype = action['type']
            if atype == 'add':
                added = []
                for index, stroke in sorted(action['strokes']):
                    if id(stroke) not in id_map:
                        self.paths.insert(min(index, len(self.paths)), stroke)
                        id_map[id(stroke)] = index
                        added.append(stroke)
                        dirty = dirty.united(self._stroke_bounds(stroke))
                self.undo_history.append({'type': 'add', 'strokes': added})
            elif atype == 'delete':
                to_pop = []
                for _index, stroke in action['strokes']:
                    idx = id_map.get(id(stroke))
                    if idx is not None:
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        to_pop.append(idx)
                for idx in sorted(to_pop, reverse=True):
                    self.paths.pop(idx)
                self.undo_history.append({'type': 'delete', 'strokes': list(action['strokes'])})
            elif atype == 'clear':
                self.undo_history.append({'type': 'clear', 'strokes': list(self.paths)})
                self.paths.clear()
                full_rebake = True
            elif atype == 'transform':
                if 'deltas' in action:
                    self.undo_history.append({'type': 'transform', 'deltas': list(action['deltas'])})
                    for d in action['deltas']:
                        stroke = d['object']
                        if id(stroke) not in id_map:
                            continue
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        fwd = d['forward']
                        stroke['path'] = fwd.map(stroke['path'])
                        stroke['obb'] = fwd.map(stroke['obb'])
                        if stroke.get('points') is not None:
                            stroke['points'] = [fwd.map(pt) for pt in stroke['points']]
                        self._restore_stroke_width_state(stroke, d['new_width'], d.get('new_unclamped'))
                        stroke['bounds'] = None
                        stroke['hit_path'] = None
                        dirty = dirty.united(self._stroke_bounds(stroke))
                else:
                    self.undo_history.append({'type': 'transform', 'states': list(action['states'])})
                    for item in action['states']:
                        stroke = item['object']
                        if id(stroke) not in id_map:
                            continue
                        dirty = dirty.united(self._stroke_bounds(stroke))
                        after = item['after']
                        stroke['path'] = QPainterPath(after['path'])
                        stroke['obb'] = QPolygonF(after['obb'])
                        if after.get('points') is None:
                            stroke.pop('points', None)
                        else:
                            stroke['points'] = [QPointF(pt) for pt in after['points']]
                        self._restore_stroke_width_state(stroke, after['pen_width'], after.get('raw_unclamped_width'))
                        stroke['bounds'] = None
                        stroke['hit_path'] = None
                        dirty = dirty.united(self._stroke_bounds(stroke))
            elif atype == 'recolor':
                self.undo_history.append({'type': 'recolor', 'items': list(action['items'])})
                for item in action['items']:
                    stroke = item['object']
                    if id(stroke) in id_map:
                        stroke['pen'].setColor(QColor(item['after']))
                        dirty = dirty.united(self._stroke_bounds(stroke))
            self._apply_undo_redo_finish(dirty, full_rebake=full_rebake)


# ── Floating Color Palette ──

class FloatingColorPalette(FloatingPanel):
    def __init__(self, signals, parent=None):
        super().__init__(signals, parent)
        self.is_detached = False
        self.toolbar = None
        self._cursor_mode_muted = False
        self._active_color = COLORS[0]

        layout = QVBoxLayout()
        layout.setContentsMargins(15, 8, 15, 15)

        self.btn_handle = DragHandle(self)
        layout.addWidget(self.btn_handle, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(5)

        title = QLabel("Colors")
        title.setStyleSheet("color: #333333; font-weight: bold; border: none; font-size: 14px;")
        layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)

        self.color_buttons = {}
        palette_grid = QGridLayout()
        palette_grid.setSpacing(8)
        for i, color_hex in enumerate(COLORS):
            btn = QPushButton()
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setFixedSize(28, 28)
            color_name = COLOR_NAMES.get(color_hex, "Color")
            btn.clicked.connect(lambda checked, c=color_hex: self._select_color(c))
            _install_fade_tooltip(btn, color_name)
            palette_grid.addWidget(btn, i // 4, i % 4)
            self.color_buttons[color_hex] = btn

        layout.addLayout(palette_grid)
        self.setLayout(layout)

        self.signals.change_color.connect(self._sync_color_selection)
        self._select_color(COLORS[0], emit=False)

    def _select_color(self, hex_color, emit=True):
        if emit:
            self.signals.change_color.emit(hex_color)
        else:
            self._sync_color_selection(hex_color)

    def _sync_color_selection(self, hex_color):
        active_color = hex_color.upper()
        self._active_color = active_color
        self._active_display_color = None
        self._active_btn = None
        for c, btn in self.color_buttons.items():
            display_color = QColor(c)
            if self._cursor_mode_muted:
                display_color = QColor(
                    int(display_color.red() * 0.68 + 128 * 0.32),
                    int(display_color.green() * 0.68 + 128 * 0.32),
                    int(display_color.blue() * 0.68 + 128 * 0.32),
                )
            display_hex = display_color.name()
            tooltip_color = "#333333" if c.upper() == "#FFFFFF" else c
            if c.upper() == active_color:
                ring_color = "#2C2C2E" if c.upper() == "#FFFFFF" else "#FFFFFF"
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {display_hex}; border-radius: 14px; border: 2px solid {ring_color}; }}"
                    f"QToolTip {{ background-color: white; color: {tooltip_color}; border: 1px solid {tooltip_color}; }}"
                )
                self._active_display_color = display_color
                self._active_btn = btn
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ background-color: {display_hex}; border-radius: 14px; border: 1px solid #D6C3A1; }}"
                    f"QToolTip {{ background-color: white; color: {tooltip_color}; border: 1px solid {tooltip_color}; }}"
                )
        self.update()

    def set_cursor_mode_muted(self, muted):
        """Mute palette swatch colors in cursor mode while preserving selection glow."""
        self._cursor_mode_muted = muted
        self._sync_color_selection(self._active_color)

    def paintEvent(self, event):
        super().paintEvent(event)
        btn = getattr(self, '_active_btn', None)
        glow_col = getattr(self, '_active_display_color', None)
        if btn is not None and glow_col is not None and btn.isVisible():
            painter = QPainter(self)
            try:
                if not painter.isActive():
                    return
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                center = QPointF(btn.geometry().center())
                grad = QRadialGradient(center, 22.0)
                c_mid = QColor(glow_col)
                c_mid.setAlpha(155)
                c_edge = QColor(glow_col)
                c_edge.setAlpha(0)
                grad.setColorAt(0.55, c_mid)
                grad.setColorAt(1.0, c_edge)
                painter.setBrush(grad)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(center, 22.0, 22.0)
            finally:
                if painter.isActive():
                    painter.end()


# ── Floating Help Window ──
HELP_WINDOW_STYLESHEET = """
    QWidget#floatingHelpWindow {
        background: transparent;
    }
    QLabel#helpTitle {
        color: #2B2113;
        font-size: 16px;
        font-weight: 700;
        background: transparent;
    }
    QLabel#helpSubtitle {
        color: #6B5B45;
        font-size: 11px;
        background: transparent;
    }
    QPushButton#helpCloseBtn {
        background-color: #E6D5B8;
        color: #3B2F1E;
        border: 1px solid #CBB692;
        border-radius: 14px;
        font-size: 14px;
        font-weight: 700;
    }
    QPushButton#helpCloseBtn:hover {
        background-color: #D6C3A1;
        color: #1F180E;
    }
    QPushButton#helpCloseBtn:pressed {
        background-color: #C6B18D;
    }
    QFrame#helpDivider {
        background-color: #D6C3A1;
        border: none;
        min-height: 1px;
        max-height: 1px;
    }
    QFrame#helpCard {
        background-color: #FAF1E4;
        border: 1px solid #DFCDAE;
        border-radius: 12px;
    }
    QLabel#helpSectionTitle {
        color: #4A3B26;
        font-size: 13px;
        font-weight: 700;
        background: transparent;
    }
    QLabel#helpKey {
        background-color: #E8D6B9;
        color: #2B2113;
        border: 1px solid #CBB692;
        border-radius: 6px;
        padding: 2px 7px;
        font-family: Consolas, "Cascadia Mono", monospace;
        font-size: 11px;
        font-weight: 700;
    }
    QLabel#helpDesc {
        color: #3E3324;
        font-size: 12px;
        background: transparent;
    }
    QLabel#helpFooterNote {
        color: #6B5B45;
        font-size: 11px;
        background: transparent;
    }
    QScrollArea {
        background: transparent;
        border: none;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 8px;
        margin: 2px 0px 2px 0px;
    }
    QScrollBar::handle:vertical {
        background: #C9B490;
        border-radius: 4px;
        min-height: 28px;
    }
    QScrollBar::handle:vertical:hover {
        background: #B59B72;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: transparent;
        height: 0px;
    }
"""


class FloatingHelpWindow(FloatingPanel):
    """Non-activating Warm Parchment help overlay listing all Pen 11 instructions & shortcuts."""

    DEFAULT_WIDTH = 430
    DEFAULT_HEIGHT = 520

    def __init__(self, signals, parent=None):
        super().__init__(signals, parent)
        self.setObjectName("floatingHelpWindow")
        self.setStyleSheet(HELP_WINDOW_STYLESHEET)

        self._panel_size = QSize(self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
        self.setFixedSize(self._panel_size)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Header with title and top-right cross close button
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(1)

        title_lbl = QLabel("Shortcuts", self)
        title_lbl.setObjectName("helpTitle")
        title_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)

        title_col.addWidget(title_lbl)
        header.addLayout(title_col, 1)

        self.btn_close = QPushButton("✕", self)
        self.btn_close.setObjectName("helpCloseBtn")
        self.btn_close.setFixedSize(28, 28)
        self.btn_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_close.setMouseTracking(True)
        self.btn_close.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        _install_fade_tooltip(self.btn_close, "Close Help")
        self.btn_close.clicked.connect(self.close_help)
        header.addWidget(self.btn_close, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)

        root.addLayout(header)

        divider = QFrame(self)
        divider.setObjectName("helpDivider")
        root.addWidget(divider)

        # Vertically scrollable content area (strictly non-focusable)
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.viewport().setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.verticalScrollBar().setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.viewport().setStyleSheet("background: transparent;")

        content = QWidget(self.scroll)
        content.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        content.setStyleSheet("background: transparent;")

        self._content_layout = QVBoxLayout(content)
        self._content_layout.setContentsMargins(0, 4, 4, 4)
        self._content_layout.setSpacing(12)
        self._section_cards = []
        self._footer_lbl = None
        self.refresh_shortcuts()

        self.scroll.setWidget(content)
        root.addWidget(self.scroll, 1)

    def refresh_shortcuts(self, settings=None, hotkey_mgr=None):
        """Rebuild clean, minimal shortcut cards reflecting active bindings and real conflicts."""
        while self._content_layout.count():
            item = self._content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._section_cards.clear()

        bindings = (settings.get('hotkey_bindings') if settings else None) or DEFAULT_HOTKEY_BINDINGS
        failed = getattr(hotkey_mgr, 'failed_hotkeys', {}) if hotkey_mgr else {}

        def _k(action_key):
            raw = bindings[action_key] if action_key in bindings else DEFAULT_HOTKEY_BINDINGS[action_key]
            return (raw or "").strip() or "Off"

        def _pair(k1, k2):
            a, b = _k(k1), _k(k2)
            if a == "Off" and b == "Off":
                return "Off"
            if a == "Off":
                return b
            if b == "Off":
                return a
            return f"{a} / {b}"

        def _mark(desc, *ids):
            if any(hid in failed for hid in ids):
                return f"{desc}  (in use)"
            return desc

        stylus_labels = {
            'none': 'Off',
            'hold_eraser': 'Eraser (hold)',
            'hold_highlighter': 'Highlighter (hold)',
            'hold_select': 'Select (hold)',
            'toggle_eraser': 'Toggle Eraser',
            'undo': 'Undo',
            'redo': 'Redo',
            'palette': 'Colors',
            'clear': 'Clear',
        }
        b1_act = settings.get('stylus_button1_action') if settings else 'hold_eraser'
        b2_act = settings.get('stylus_button2_action') if settings else 'undo'

        sections = [
            ("Tools", [
                (_k('pen'), _mark("Pen", 1)),
                (_k('highlighter'), _mark("Highlighter", 2)),
                (_k('eraser'), _mark("Eraser", 3)),
                (_k('select'), _mark("Select", 9)),
                (_k('visibility_toggle'), _mark("Show / Hide", 8)),
                (_k('cursor_toggle'), _mark("Cursor Mode", 7)),
                (_k('quit'), _mark("Quit", 6)),
            ]),
            ("Canvas", [
                (_k('undo'), _mark("Undo", 10)),
                (_pair('redo', 'redo_alt'), _mark("Redo", 16, 17)),
                (_k('palette'), _mark("Colors", 14)),
                (_k('background'), _mark("Whiteboard", 15)),
                (_k('clear'), _mark("Clear", 11)),
            ]),
            ("Size", [
                ("Shift + Wheel", "Brush size"),
                (_pair('size_up', 'size_down'), _mark("Size + / -", 12, 13)),
            ]),
            ("Select & Shapes", [
                ("Shift + Drag", "Lock shape"),
                ("Alt + Resize", "Scale width"),
                ("Delete / Backspace", "Delete"),
                ("Esc", "Cancel"),
            ]),
            ("Stylus", [
                ("Button 1", stylus_labels.get(b1_act, 'Eraser (hold)')),
                ("Button 2", stylus_labels.get(b2_act, 'Undo')),
            ]),
        ]

        content = self._content_layout.parentWidget()
        for heading, rows in sections:
            card = self._build_section_card(content, heading, rows)
            self._section_cards.append(card)
            self._content_layout.addWidget(card)

        self._footer_lbl = QLabel("Tray → Settings & Shortcuts...", content)
        self._footer_lbl.setObjectName("helpFooterNote")
        self._footer_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self._content_layout.addWidget(self._footer_lbl)
        self._content_layout.addStretch(1)

    def _build_section_card(self, parent, heading, rows):
        """Create one Warm Parchment card containing key-badge rows."""
        card = QFrame(parent)
        card.setObjectName("helpCard")
        card.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(7)

        title = QLabel(heading, card)
        title.setObjectName("helpSectionTitle")
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        card_layout.addWidget(title)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)

        for row_idx, (keys_text, desc_text) in enumerate(rows):
            key_lbl = QLabel(keys_text, card)
            key_lbl.setObjectName("helpKey")
            key_lbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            key_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)

            desc_lbl = QLabel(desc_text, card)
            desc_lbl.setObjectName("helpDesc")
            desc_lbl.setWordWrap(True)
            desc_lbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            desc_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)

            grid.addWidget(key_lbl, row_idx, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            grid.addWidget(desc_lbl, row_idx, 1, Qt.AlignmentFlag.AlignVCenter)

        card_layout.addLayout(grid)
        return card

    def sizeHint(self):
        return QSize(self._panel_size)

    def prepare_for_screen(self, screen):
        """Clamp panel dimensions safely to the target monitor's available work area before fade-in."""
        avail = _safe_screen_rect(screen=screen, available=True)
        w = max(300, min(self.DEFAULT_WIDTH, avail.width() - 24))
        h = max(320, min(self.DEFAULT_HEIGHT, avail.height() - 24))
        new_size = QSize(w, h)
        if (
            self._panel_size != new_size
            or self.size() != new_size
            or self.minimumSize() != new_size
            or self.maximumSize() != new_size
        ):
            self._panel_size = new_size
            self.setFixedSize(new_size)

    def close_help(self):
        """Fade out cleanly when the header cross button is clicked."""
        self.fade_out(120)

    def closeEvent(self, event):
        if getattr(self, '_opacity_anim', None) is not None:
            self._opacity_anim.stop()
        super().closeEvent(event)


# ── Main Toolbar ──

class ToolbarWindow(QWidget):
    def __init__(self, signals, parent=None):
        super().__init__(parent)
        self.signals = signals
        self.active_tool_btn = None
        self.has_been_dragged = False
        self._press_mouse_global = None
        self._press_window_pos = None
        self._cursor_mode_button_effects = {}
        self._last_cursor_muted = None
        self._last_cursor_icon_state = None
        self._bg_path_size = None
        self._bg_path = None
        self._size_menus = []
        self._density_mode = None
        self._collapsed_target_height = 80
        self._shape_icon_size = 24

        self.setWindowFlags(
            Qt.WindowType.Tool |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setStyleSheet(TOOLBAR_STYLESHEET)
        self._size_feedback = SizeFeedback()

        # Collapse/Expand Animation State
        self._collapse_state = 0  # 0=EXPANDED, 1=COLLAPSING, 2=COLLAPSED, 3=EXPANDING
        self._full_height = None
        self._collapsible_widgets = []
        self._collapsible_separators = []

        # Height shrink/expand animation (parented so no leak)
        self._height_anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._height_anim.finished.connect(self._on_height_anim_finished)

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 8, 10, 12)
        layout.setSpacing(8)

        # ── Group 1: Navigation ──
        self.btn_handle = DragHandle(self)
        layout.addWidget(self.btn_handle, alignment=Qt.AlignmentFlag.AlignHCenter)

        layout.addSpacing(2)

        self.btn_visibility = self._create_tool_button(
            "🐵", "Hide Canvas (Ctrl+Shift+1)", self.signals.toggle_visibility.emit
        )
        layout.addWidget(self.btn_visibility, alignment=Qt.AlignmentFlag.AlignCenter)

        self.btn_cursor = self._create_tool_button(
            "🐒", "Enable Cursor Mode (Ctrl+Shift+2)", self.signals.toggle_cursor_mode.emit
        )
        layout.addWidget(self.btn_cursor, alignment=Qt.AlignmentFlag.AlignCenter)
        self._add_separator(layout)

        # ── Group 2: Drawing Tools ──

        self.btn_select = self._create_tool_button("↖️", "Selection Mode (Ctrl+Alt+S)",
            lambda: self._set_active_tool(self.btn_select, self.signals.switch_select.emit))
        layout.addWidget(self.btn_select, alignment=Qt.AlignmentFlag.AlignCenter)

        self.btn_pen = self._create_hold_button("🖊️", "Pen (Ctrl+1) - Hold for Size",
            lambda: self._set_active_tool(self.btn_pen, self.signals.switch_pen.emit))
        self._setup_size_menu(self.btn_pen, [2, 4, 8, 12, 20, 30], lambda s: (self.signals.switch_pen.emit(), self.signals.change_pen_size.emit(s)))
        layout.addWidget(self.btn_pen, alignment=Qt.AlignmentFlag.AlignCenter)

        self.btn_hl = self._create_hold_button("🖍️", "Highlighter (Ctrl+2) - Hold for Size",
            lambda: self._set_active_tool(self.btn_hl, self.signals.switch_highlighter.emit))
        self._setup_size_menu(self.btn_hl, [5, 15, 25, 35, 45, 80], lambda s: (self.signals.switch_highlighter.emit(), self.signals.change_highlighter_size.emit(s)))
        layout.addWidget(self.btn_hl, alignment=Qt.AlignmentFlag.AlignCenter)

        self.btn_shape = self._create_click_button("📐", "")
        self.shape_menu = CustomHoverMenu(self)
        
        # Use crisp programmatically generated icons for shapes
        self.shape_menu.add_action(create_shape_icon(ShapeType.LINE), "Line", lambda: self._select_shape(ShapeType.LINE))
        self.shape_menu.add_action(create_shape_icon(ShapeType.ARROW), "Arrow", lambda: self._select_shape(ShapeType.ARROW))
        self.shape_menu.add_action(create_shape_icon(ShapeType.RECTANGLE), "Rectangle", lambda: self._select_shape(ShapeType.RECTANGLE))
        self.shape_menu.add_action(create_shape_icon(ShapeType.ROUNDED_RECTANGLE), "Rounded Rectangle", lambda: self._select_shape(ShapeType.ROUNDED_RECTANGLE))
        self.shape_menu.add_action(create_shape_icon(ShapeType.CIRCLE), "Circle", lambda: self._select_shape(ShapeType.CIRCLE))
        self.shape_menu.add_action(create_shape_icon(ShapeType.TRIANGLE), "Triangle", lambda: self._select_shape(ShapeType.TRIANGLE))
        
        self.btn_shape.set_menu(self.shape_menu)
        
        self.current_shape_type = ShapeType.LINE
        self.btn_shape.clicked.connect(lambda: self._set_active_tool(self.btn_shape, lambda: self.signals.switch_shape.emit(self.current_shape_type)))
        
        layout.addWidget(self.btn_shape, alignment=Qt.AlignmentFlag.AlignCenter)

        self.btn_eraser = self._create_hold_button("🧽", "Eraser (Ctrl+3) - Hold for Size",
            lambda: self._set_active_tool(self.btn_eraser, self.signals.switch_eraser.emit))
        self._setup_size_menu(self.btn_eraser, [10, 20, 40, 60, 80, 100], lambda s: (self.signals.switch_eraser.emit(), self.signals.change_eraser_size.emit(s)))
        layout.addWidget(self.btn_eraser, alignment=Qt.AlignmentFlag.AlignCenter)
        self.signals.size_changed.connect(self._show_size_feedback)

        self._add_separator(layout)

        # ── Group 3: Colors ──
        self.btn_palette = self._create_tool_button("🎨", "", self.signals.toggle_color_palette.emit)
        layout.addWidget(self.btn_palette, alignment=Qt.AlignmentFlag.AlignCenter)
        self._add_separator(layout)

        # ── Group 4: Actions ──
        self.btn_bg = self._add_button(layout, "⬜", "Toggle Whiteboard/Blackboard (Ctrl+B)", self.signals.toggle_background.emit)
        self.btn_clear = self._add_button(layout, "🗑️", "Clear Screen (Ctrl+Shift+C)", self.signals.clear_screen.emit)

        self.btn_info = QPushButton("i")
        self.btn_info.setObjectName("infoBtn")
        self.btn_info.setFixedSize(24, 24)
        self.btn_info.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_info.setMouseTracking(True)
        self.btn_info.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.btn_info.setCursor(Qt.CursorShape.PointingHandCursor)
        _install_fade_tooltip(self.btn_info, "Instructions & Shortcuts")
        self.btn_info.clicked.connect(self.signals.toggle_help.emit)
        layout.addWidget(self.btn_info, alignment=Qt.AlignmentFlag.AlignCenter)

        self.setLayout(layout)
        self._layout = layout

        # Build list of widgets to hide during collapse
        self._collapsible_widgets = [
            self.btn_cursor, self.btn_select, self.btn_pen, self.btn_hl,
            self.btn_shape, self.btn_eraser, self.btn_palette, self.btn_bg,
            self.btn_clear, self.btn_info,
        ]
        # Find all separator QFrames in the layout
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item and item.widget() and item.widget().objectName() == "separator":
                self._collapsible_separators.append(item.widget())
        
        # Connect signals to active state
        self.signals.switch_shape.connect(lambda s: self._set_active_tool(self.btn_shape, lambda: None))
        self.signals.switch_select.connect(lambda: self._set_active_tool(self.btn_select, lambda: None))

        # Initial active tool
        self._set_active_tool(self.btn_pen, None)

        # Sync active tool from keyboard shortcuts
        self.signals.switch_pen.connect(lambda: self._set_active_tool(self.btn_pen, None))
        self.signals.switch_highlighter.connect(lambda: self._set_active_tool(self.btn_hl, None))
        self.signals.switch_eraser.connect(lambda: self._set_active_tool(self.btn_eraser, None))
        self.signals.switch_cursor.connect(
            lambda: self._set_active_tool(self.btn_cursor, None) if getattr(self, 'ink_visible', True) else None
        )
        self.signals.visibility_changed.connect(self._on_visibility_changed)
        self.signals.background_changed.connect(self._on_background_changed)
        self._apply_viewport_density()

    def _apply_viewport_density(self, screen=None):
        """Adapt button sizes, spacing, and margins cleanly on low-height / high-DPI viewports."""
        pos_pt = self.geometry().center() if self.width() > 0 else None
        avail = _safe_screen_rect(screen=screen, pos=pos_pt, available=True)
        avail_h = avail.height()
        if avail_h < 470:
            tier, btn_sz, info_sz, spacing, margins, icon_sz, panel_w, collapsed_h = (
                "ultra", 22, 18, 2, (6, 4, 6, 4), 16, 56, 48
            )
        elif avail_h < 590:
            tier, btn_sz, info_sz, spacing, margins, icon_sz, panel_w, collapsed_h = (
                "compact", 30, 20, 4, (8, 6, 8, 6), 20, 68, 64
            )
        else:
            tier, btn_sz, info_sz, spacing, margins, icon_sz, panel_w, collapsed_h = (
                "normal", 36, 24, 8, (10, 8, 10, 12), 24, 80, 80
            )
        self._collapsed_target_height = collapsed_h
        if self._density_mode == tier:
            return
        self._density_mode = tier
        self._shape_icon_size = icon_sz
        for btn in (
            self.btn_visibility, self.btn_cursor, self.btn_select, self.btn_pen,
            self.btn_hl, self.btn_shape, self.btn_eraser, self.btn_palette,
            self.btn_bg, self.btn_clear,
        ):
            btn.setFixedSize(btn_sz, btn_sz)
        self.btn_info.setFixedSize(info_sz, info_sz)
        self.btn_shape.setIconSize(QSize(icon_sz, icon_sz))
        self._layout.setContentsMargins(*margins)
        self._layout.setSpacing(spacing)
        self._layout.activate()
        self._bg_path_size = None
        self._bg_path = None
        if self._collapse_state == 0:
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            sh = self.sizeHint().height()
            self._full_height = sh
            self.resize(panel_w, sh)
        elif self._collapse_state == 2:
            self._full_height = None
            self.setFixedHeight(collapsed_h)
            self.resize(panel_w, collapsed_h)
        else:
            self._full_height = None
            self.resize(panel_w, self.height())

    def _on_background_changed(self, mode):
        if not hasattr(self, 'btn_bg') or self.btn_bg is None:
            return
        if mode == BackgroundMode.WHITEBOARD:
            self.btn_bg.setText("⬛")
            _install_fade_tooltip(self.btn_bg, "Switch to Blackboard (Ctrl+B)")
            self.btn_bg.setObjectName("activeBg")
        elif mode == BackgroundMode.BLACKBOARD:
            self.btn_bg.setText("🖥️")
            _install_fade_tooltip(self.btn_bg, "Switch to Transparent Canvas (Ctrl+B)")
            self.btn_bg.setObjectName("activeBg")
        else:
            self.btn_bg.setText("⬜")
            _install_fade_tooltip(self.btn_bg, "Switch to Whiteboard (Ctrl+B)")
            self.btn_bg.setObjectName("")
        self.btn_bg.style().unpolish(self.btn_bg)
        self.btn_bg.style().polish(self.btn_bg)


    def _on_visibility_changed(self, visible):
        self.ink_visible = visible
        disable_when_hidden = [
            self.btn_cursor, self.btn_select, self.btn_eraser, self.btn_shape,
            self.btn_palette, getattr(self, 'btn_bg', None), getattr(self, 'btn_clear', None),
        ]
        for btn in disable_when_hidden:
            if btn:
                btn.setEnabled(visible)

        self._update_cursor_button_icon()
        self._update_cursor_mode_fade()
        if not visible:
            self.start_collapse()
        else:
            self.start_expand()

    def sync_shape_icon(self, shape_type):
        """Sync shape button icon to shape_type without emitting signals."""
        self.current_shape_type = shape_type
        self.btn_shape.setText("")
        self.btn_shape.setIcon(create_shape_icon(shape_type))
        isz = getattr(self, '_shape_icon_size', 24)
        self.btn_shape.setIconSize(QSize(isz, isz))

    def _select_shape(self, shape_type):
        self.sync_shape_icon(shape_type)
        self._set_active_tool(self.btn_shape, lambda: self.signals.switch_shape.emit(shape_type))
        self.shape_menu.hide_menu()

    # ── Button factory helpers ──

    def _create_tool_button(self, icon, tooltip, callback):
        btn = QPushButton()
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setText(icon)
        btn.setFixedSize(36, 36)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMouseTracking(True)
        btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        btn.clicked.connect(callback)
        _install_fade_tooltip(btn, tooltip)
        return btn

    def _create_hold_button(self, icon, tooltip, callback):
        btn = HoldButton(icon, tooltip)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setFixedSize(36, 36)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMouseTracking(True)
        btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        btn.clicked.connect(callback)
        _install_fade_tooltip(btn, tooltip)
        return btn

    def _create_click_button(self, icon, tooltip):
        btn = ClickMenuButton(icon, tooltip)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setFixedSize(36, 36)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMouseTracking(True)
        btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            _install_fade_tooltip(btn, tooltip)
        return btn

    def _setup_size_menu(self, btn, sizes, signal_emitter):
        menu = QMenu(self)
        menu.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        menu.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
        menu.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._size_menus.append(menu)
        labels = ["Mini", "Small", "Medium", "Big", "Large", "Maximum"]
        for label, size in zip(labels, sizes):
            menu.addAction(label, lambda checked=False, s=size: signal_emitter(s))
        def _show_size_menu(b=btn, m=menu):
            coordinator = getattr(self, 'main_coordinator', None)
            help_win = getattr(coordinator, 'help_window', None)
            if help_win and help_win._fade_state in (1, 2):
                help_win.fade_out(120)
            pos = FloatingPanel._smart_position(m, b, prefer_left=False, gap=5)
            m.popup(pos)
            exclude_from_capture(m)
            _apply_win32_exstyle(m, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)
            if coordinator is not None and getattr(coordinator, 'overlay', None) is not None:
                _set_win32_owner(m, coordinator.overlay)
            _set_topmost_noactivate(m)
        btn.hold_triggered.connect(_show_size_menu)
        if hasattr(self.signals, 'dismiss_transient_flyouts'):
            self.signals.dismiss_transient_flyouts.connect(menu.hide)

    def _show_size_feedback(self, tool_name, size):
        anchors = {
            "Pen": self.btn_pen,
            "Highlighter": self.btn_hl,
            "Eraser": self.btn_eraser,
            "Shape": self.btn_shape,
        }
        anchor = anchors.get(tool_name)
        if anchor is not None and self.isVisible() and self._collapse_state == 0:
            self._size_feedback.show_for(tool_name, size, anchor)

    def hide_size_feedback(self):
        self._size_feedback.hide_immediately()

    def _set_active_tool(self, btn, callback):
        if getattr(self, 'active_tool_btn', None) is not btn:
            if getattr(self, 'active_tool_btn', None):
                self.active_tool_btn.setObjectName("")
                self.active_tool_btn.style().unpolish(self.active_tool_btn)
                self.active_tool_btn.style().polish(self.active_tool_btn)
            self.active_tool_btn = btn
            btn.setObjectName("activeTool")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            self._update_cursor_button_icon()
            self._update_cursor_mode_fade()
        if callback:
            callback()

    def _update_cursor_mode_fade(self):
        """Mute toolbar buttons in cursor mode via QSS property (zero QGraphicsOpacityEffect FBOs)."""
        is_cursor_active = (
            getattr(self, 'active_tool_btn', None) == self.btn_cursor
            and getattr(self, 'ink_visible', True)
        )
        for button in self.findChildren(QPushButton):
            keep_full = (button is self.btn_cursor and is_cursor_active)
            btn_muted = bool(is_cursor_active and not keep_full)
            target_opacity = 0.68 if btn_muted else 1.0
            state = self._cursor_mode_button_effects.get(button)
            if state is None:
                state = _ButtonOpacityState(target_opacity)
                self._cursor_mode_button_effects[button] = state
                button.destroyed.connect(
                    lambda _obj=None, m=self._cursor_mode_button_effects, b=button: m.pop(b, None)
                )
            else:
                state.setOpacity(target_opacity)
            if button.property("cursorMuted") != btn_muted:
                button.setProperty("cursorMuted", btn_muted)
                button.style().unpolish(button)
                button.style().polish(button)

        if self._last_cursor_muted != is_cursor_active:
            self._last_cursor_muted = is_cursor_active
            coordinator = getattr(self, 'main_coordinator', None)
            palette = getattr(coordinator, 'color_palette', None)
            if palette is not None:
                palette.set_cursor_mode_muted(is_cursor_active)

    def _update_cursor_button_icon(self):
        ink_vis = getattr(self, 'ink_visible', True)
        is_cursor_active = (getattr(self, 'active_tool_btn', None) == self.btn_cursor) and ink_vis
        state = (ink_vis, is_cursor_active)
        if self._last_cursor_icon_state == state:
            return
        self._last_cursor_icon_state = state

        if ink_vis:
            self.btn_visibility.setText("🐵")
            _install_fade_tooltip(self.btn_visibility, "Hide Canvas (Ctrl+Shift+1)")
        else:
            self.btn_visibility.setText("🙈")
            _install_fade_tooltip(self.btn_visibility, "Show Canvas (Ctrl+Shift+1)")

        self.btn_cursor.setText("🐒")
        _install_fade_tooltip(
            self.btn_cursor,
            "Disable Cursor Mode (Ctrl+Shift+2)" if is_cursor_active else "Enable Cursor Mode (Ctrl+Shift+2)",
        )

    def _add_button(self, layout, icon, tooltip, callback):
        btn = QPushButton()
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setText(icon)
        btn.setFixedSize(36, 36)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMouseTracking(True)
        btn.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        btn.clicked.connect(callback)
        _install_fade_tooltip(btn, tooltip)  # use custom fade tooltip, not native flickering one
        layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)
        return btn

    @staticmethod
    def _add_separator(layout):
        sep = QFrame()
        sep.setObjectName("separator")
        layout.addWidget(sep)

    # ── Collapse / Expand Animation ──

    def start_collapse(self):
        """Smoothly shrink toolbar to clean pill (handle + unhide button only)."""
        self._size_feedback.hide_immediately()
        if hasattr(self.signals, 'dismiss_transient_flyouts'):
            self.signals.dismiss_transient_flyouts.emit()
        for m in getattr(self, '_size_menus', ()):
            m.hide()
        if self._collapse_state in (1, 2):  # Already collapsing or collapsed
            return
        if self._collapse_state == 3:  # Currently expanding — reverse smoothly from current height
            self._height_anim.stop()
            start_h = self.height()
        else:
            if getattr(self, '_full_height', None) is None or self._collapse_state == 0:
                self._full_height = max(self.height(), self.sizeHint().height())
            start_h = self._full_height

        self._collapse_state = 1  # COLLAPSING

        # Lock current height so hiding buttons doesn't cause visual jump
        self.setFixedHeight(start_h)

        # Hide all collapsible buttons and separators so layout does not squeeze
        for w in self._collapsible_widgets:
            w.hide()
        for s in self._collapsible_separators:
            s.hide()

        # Release fixed height lock and set up animation constraints
        self.setMinimumHeight(0)
        self.setMaximumHeight(start_h)

        target_height = getattr(self, '_collapsed_target_height', 80)

        self._height_anim.setPropertyName(b"maximumHeight")
        self._height_anim.setDuration(240)
        self._height_anim.setStartValue(start_h)
        self._height_anim.setEndValue(target_height)
        self._height_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._height_anim.start()

    def start_expand(self):
        """Smoothly expand toolbar from pill back to full size."""
        self._apply_viewport_density(self.screen())
        if self._collapse_state in (0, 3):  # Already expanded or expanding
            return
        if self._collapse_state == 1:  # Currently collapsing — reverse cleanly
            self._height_anim.stop()

        if self._full_height is None:
            self.setUpdatesEnabled(False)
            try:
                for w in self._collapsible_widgets:
                    w.show()
                for s in self._collapsible_separators:
                    s.show()
                self._layout.activate()
                self._full_height = self.sizeHint().height()
            finally:
                for w in self._collapsible_widgets:
                    w.hide()
                for s in self._collapsible_separators:
                    s.hide()
                self.setUpdatesEnabled(True)

        self._collapse_state = 3  # EXPANDING

        current_h = self.height()
        target_h = self._full_height or self.sizeHint().height()

        # Screen overflow guard: nudge toolbar up if full-size would go off-screen
        avail = _safe_screen_rect(pos=self.geometry().center(), available=True)
        if self.y() + target_h > avail.bottom():
            new_y = max(avail.top(), avail.bottom() - target_h - 4)
            self.move(self.x(), new_y)

        # Ensure collapsible widgets remain hidden during the height transition
        for w in self._collapsible_widgets:
            w.hide()
        for s in self._collapsible_separators:
            s.hide()

        # Animate minimumHeight upward so collapsed layout does not pin widget height at collapsed height
        self.setMaximumHeight(target_h)
        self.setMinimumHeight(current_h)

        self._height_anim.setPropertyName(b"minimumHeight")
        self._height_anim.setDuration(240)
        self._height_anim.setStartValue(current_h)
        self._height_anim.setEndValue(target_h)
        self._height_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._height_anim.start()

    def _on_height_anim_finished(self):
        """Handle animation completion for both collapse and expand."""
        if self._collapse_state == 1:  # Was collapsing → now collapsed
            self._collapse_state = 2
            self.setFixedHeight(getattr(self, '_collapsed_target_height', 80))

        elif self._collapse_state == 3:  # Was expanding → now expanded
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)  # QWIDGETSIZE_MAX
            if self._full_height:
                self.setFixedHeight(self._full_height)

            # Show all buttons and separators now that toolbar is full size
            for w in self._collapsible_widgets:
                w.show()
            for s in self._collapsible_separators:
                s.show()

            # Switch icon to drawing mode / cursor mode at the moment of completion
            self._update_cursor_button_icon()
            self._update_cursor_mode_fade()

            self._collapse_state = 0
            # Signal coordinators: toolbar is fully expanded and visible
            self.signals.toolbar_expanded.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_mouse_global = event.globalPosition().toPoint()
            self._press_window_pos = self.pos()
            if hasattr(self, 'signals') and self.signals and hasattr(self.signals, 'dismiss_transient_flyouts'):
                self.signals.dismiss_transient_flyouts.emit()
            tip = FadeTooltip.active_instance()
            if tip is not None:
                tip.hide_immediately()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_mouse_global is not None and self._press_window_pos is not None:
            mouse_vector = event.globalPosition().toPoint() - self._press_mouse_global
            unconstrained_pos = self._press_window_pos + mouse_vector

            if hasattr(self, 'btn_handle') and self.btn_handle is not None:
                h_x, h_y = self.btn_handle.x(), self.btn_handle.y()
                h_w, h_h = self.btn_handle.width(), self.btn_handle.height()
            else:
                h_x, h_y = 20, 8
                h_w, h_h = 40, 12

            unconstrained_handle_rect = QRect(
                unconstrained_pos.x() + h_x,
                unconstrained_pos.y() + h_y,
                h_w, h_h,
            )
            screen = (
                QApplication.screenAt(unconstrained_handle_rect.center())
                or QApplication.screenAt(event.globalPosition().toPoint())
                or QApplication.primaryScreen()
            )
            avail = _safe_screen_rect(screen=screen, available=True)
            margin = 4

            clamped_handle_x = max(avail.left() + margin, min(avail.right() - h_w - margin, unconstrained_handle_rect.left()))
            clamped_handle_y = max(avail.top() + margin, min(avail.bottom() - h_h - margin, unconstrained_handle_rect.top()))

            clamped_parent_pos = QPoint(clamped_handle_x - h_x, clamped_handle_y - h_y)
            old_pos = self.pos()
            self.move(clamped_parent_pos)
            self.has_been_dragged = True

            actual_delta = clamped_parent_pos - old_pos
            if not actual_delta.isNull():
                if hasattr(self, 'signals') and hasattr(self.signals, 'toolbar_moved'):
                    self.signals.toolbar_moved.emit(actual_delta)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton or self._press_mouse_global is not None:
            self._press_mouse_global = None
            self._press_window_pos = None
            coord = getattr(self, 'main_coordinator', None)
            if coord is not None:
                coord._save_toolbar_position()
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._apply_viewport_density(self.screen())
        exclude_from_capture(self)
        _sync_native_hwnd_props(self)
        _apply_win32_exstyle(self, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)
        coord = getattr(self, 'main_coordinator', None)
        if coord is not None and hasattr(coord, '_bind_floating_owners'):
            coord._bind_floating_owners()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self._bg_path_size = None
            self._bg_path = None
            self._apply_viewport_density(self.screen())
            if hasattr(self, 'current_shape_type') and hasattr(self, 'btn_shape'):
                self.sync_shape_icon(self.current_shape_type)
            self.update()
        elif event.type() == QEvent.Type.WinIdChange:
            exclude_from_capture(self)
            _sync_native_hwnd_props(self)
            coord = getattr(self, 'main_coordinator', None)
            if coord is not None and hasattr(coord, '_bind_floating_owners'):
                coord._bind_floating_owners()
        super().changeEvent(event)

    def nativeEvent(self, event_type, message):
        handled = _handle_noactivate_native_event(event_type, message)
        if handled is not None:
            return handled
        return False, 0

    def closeEvent(self, event):
        if getattr(self, '_height_anim', None) is not None:
            self._height_anim.stop()
        for m in getattr(self, '_size_menus', ()):
            try:
                m.close()
            except Exception:
                pass
        if getattr(self, '_size_feedback', None) is not None:
            self._size_feedback.close()
        super().closeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            sz = self.size()
            if self._bg_path_size != sz or self._bg_path is None:
                path = QPainterPath()
                path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 20, 20)
                self._bg_path = path
                self._bg_path_size = sz
            painter.fillPath(self._bg_path, QColor('#F5E8D5'))
            painter.setPen(QPen(QColor('#D6C3A1'), 1))
            painter.drawPath(self._bg_path)
        finally:
            if painter.isActive():
                painter.end()

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, 'shape_menu') and self.shape_menu and self.shape_menu.isVisible() and self.shape_menu._fade_state in (1, 2):
            pos = FloatingPanel._smart_position(self.shape_menu, self.btn_shape, prefer_left=True, gap=5)
            self.shape_menu.move(pos)


# ── System Tray ──


def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    base_path = getattr(sys, '_MEIPASS', None)
    if not base_path:
        if getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

class AppSystemTray(QSystemTrayIcon):
    def __init__(self, signals, parent=None):
        icon = QIcon()
        ico_path = resource_path("app_icon.ico")
        png_path = resource_path("app_icon.png")
        if os.path.exists(ico_path):
            icon.addFile(ico_path)
        if os.path.exists(png_path):
            icon.addFile(png_path)
        if icon.isNull():
            # Robust painted fallback icon: crisp, rounded Pen 11 badge (never transparent!)
            pixmap = QPixmap(32, 32)
            pixmap.fill(Qt.GlobalColor.transparent)
            p = QPainter(pixmap)
            try:
                if p.isActive():
                    p.setRenderHint(QPainter.RenderHint.Antialiasing)
                    p.setBrush(QColor("#007AFF"))
                    p.setPen(Qt.PenStyle.NoPen)
                    p.drawRoundedRect(0, 0, 32, 32, 7, 7)
                    p.setPen(QPen(QColor("white"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLine(8, 24, 24, 8)
            finally:
                if p.isActive():
                    p.end()
            icon = QIcon(pixmap)
        super().__init__(icon, parent)
        self.setToolTip("Pen 11")

        self._about_box = None
        self._menu = QMenu()
        self.action_visibility = self._menu.addAction("Toggle Ink Visibility (Ctrl+Shift+1)")
        self.action_visibility.triggered.connect(signals.toggle_visibility.emit)
        self.action_cursor = self._menu.addAction("Toggle Cursor Mode (Ctrl+Shift+2)")
        self.action_cursor.triggered.connect(signals.toggle_cursor_mode.emit)
        self._menu.addAction("Clear Screen (Ctrl+Shift+C)").triggered.connect(signals.clear_screen.emit)
        self._menu.addSeparator()
        self.action_scale_stroke_width = self._menu.addAction("Scale Stroke Width on Resize")
        self.action_scale_stroke_width.setCheckable(True)
        self.action_scale_stroke_width.setChecked(False)
        self.action_scale_stroke_width.triggered.connect(signals.toggle_scale_stroke_width.emit)
        self.action_tablet_fg_mode = self._menu.addAction("Tablet Profile Mode (Activate on Draw)")
        self.action_tablet_fg_mode.setCheckable(True)
        self.action_tablet_fg_mode.setChecked(False)
        self.action_tablet_fg_mode.triggered.connect(signals.toggle_tablet_foreground_mode.emit)
        self._menu.addAction("Settings & Shortcuts...").triggered.connect(signals.open_settings_dialog.emit)
        self._menu.addSeparator()
        self._menu.addAction("About").triggered.connect(self._show_about)
        self._menu.addAction("Exit (Ctrl+Q)").triggered.connect(signals.exit_app.emit)
        self.setContextMenu(self._menu)

    def sync_scale_stroke_width(self, enabled):
        self.action_scale_stroke_width.setChecked(bool(enabled))

    def sync_tablet_foreground_mode(self, enabled):
        self.action_tablet_fg_mode.setChecked(bool(enabled))

    def sync_visibility(self, visible):
        self.action_cursor.setEnabled(bool(visible))

    def _show_about(self):
        if self._about_box is not None and self._about_box.isVisible():
            self._about_box.raise_()
            return
        box = QMessageBox(
            QMessageBox.Icon.Information,
            "About Pen 11",
            "Pen 11 v2.4.0\n\nDeveloped by Narayan Dev\n\nAn optimized screen annotation tool for Windows 11.",
            QMessageBox.StandardButton.Ok,
        )
        box.setModal(False)
        box.setWindowModality(Qt.WindowModality.NonModal)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        box.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
        box.setWindowIcon(self.icon())
        self._about_box = box
        box.finished.connect(
            lambda _res=0, b=box: setattr(self, '_about_box', None)
            if getattr(self, '_about_box', None) is b else None
        )
        box.destroyed.connect(
            lambda _obj=None, b=box: setattr(self, '_about_box', None)
            if getattr(self, '_about_box', None) is b else None
        )
        box.open()
        _apply_win32_exstyle(box, add_flags=WS_EX_NOACTIVATE, insert_after=HWND_TOPMOST)


# ── Native Win32 Global Hotkeys ──

VK_1 = 0x31
VK_2 = 0x32
VK_3 = 0x33
VK_B = 0x42
VK_C = 0x43
VK_P = 0x50
VK_Q = 0x51
VK_S = 0x53
VK_Y = 0x59
VK_Z = 0x5A
VK_OEM_4 = 0xDB  # '['
VK_OEM_6 = 0xDD  # ']'
VK_OEM_PLUS = 0xBB   # '=' / '+'
VK_OEM_MINUS = 0xBD  # '-' / '_'

def _get_foreground_hkl():
    if sys.platform != "win32":
        return None
    try:
        fg = _user32.GetForegroundWindow()
        tid = _user32.GetWindowThreadProcessId(fg, None) if fg else 0
        return _user32.GetKeyboardLayout(tid)
    except Exception:
        return None


def _resolve_unshifted_vk(ch, fallback_vk):
    """Resolve virtual key for a character against the active foreground keyboard layout."""
    if sys.platform != "win32":
        return fallback_vk
    try:
        hkl = _get_foreground_hkl()
        vk_scan = _user32.VkKeyScanExW(ch, hkl) if hkl else _user32.VkKeyScanW(ch)
        if vk_scan != -1 and ((vk_scan >> 8) & 0xFF) == 0:
            return vk_scan & 0xFF
    except Exception:
        pass
    return fallback_vk


_NAMED_VK_MAP = {
    '[': VK_OEM_4, ']': VK_OEM_6, '=': VK_OEM_PLUS, '+': VK_OEM_PLUS, '-': VK_OEM_MINUS,
    'NUM+': 0x6B, 'NUM-': 0x6D, 'NUMPAD+': 0x6B, 'NUMPAD-': 0x6D,
    ',': 0xBC, '.': 0xBE, ';': 0xBA, '/': 0xBF, '\\': 0xDC, 'SPACE': 0x20,
    'UP': 0x26, 'DOWN': 0x28, 'LEFT': 0x25, 'RIGHT': 0x27,
    'HOME': 0x24, 'END': 0x23, 'PGUP': 0x21, 'PGDN': 0x22,
    'DELETE': 0x2E, 'DEL': 0x2E, 'BACKSPACE': 0x08, 'ESC': 0x1B, 'ESCAPE': 0x1B,
    'TAB': 0x09, 'ENTER': 0x0D, 'RETURN': 0x0D,
}

# (hotkey_id, action_key, display_name, base_global, allow_repeat, dynamic_char)
HOTKEY_SPECS = [
    (1, 'pen', 'Pen Tool', 'tool_toggle', False, None),
    (2, 'highlighter', 'Highlighter Tool', 'tool_toggle', False, None),
    (3, 'eraser', 'Eraser Tool', 'tool_toggle', False, None),
    (9, 'select', 'Selection / Lasso', True, False, None),
    (7, 'cursor_toggle', 'Toggle Cursor Mode', 'canvas_visible', False, None),
    (8, 'visibility_toggle', 'Hide / Show Canvas', True, False, None),
    (6, 'quit', 'Quit Pen 11', 'tool_toggle', False, None),
    (10, 'undo', 'Undo', False, False, None),
    (16, 'redo', 'Redo', False, False, None),
    (17, 'redo_alt', 'Redo (Alt)', False, False, None),
    (11, 'clear', 'Clear Screen', False, False, None),
    (12, 'size_up', 'Brush Size +', False, True, ']'),
    (13, 'size_down', 'Brush Size -', False, True, '['),
    (14, 'palette', 'Toggle Color Palette', False, False, None),
    (15, 'background', 'Cycle Whiteboard / Blackboard', False, False, None),
]


def parse_hotkey_string(chord_str):
    """Parse 'Ctrl+Shift+1' style string into (mod, vk, canonical_label) or None if disabled/invalid."""
    if not isinstance(chord_str, str):
        return None
    raw = chord_str.strip()
    if not raw:
        return None
    parts = [p.strip() for p in raw.split('+')]
    if raw.endswith('++'):
        parts = [p.strip() for p in raw[:-2].split('+') if p.strip()] + ['+']
    elif raw.upper().endswith(('+NUM+', '+NUMPAD+')):
        prefix = raw[:-1]
        parts = [p.strip() for p in prefix.split('+') if p.strip()]
        parts[-1] = parts[-1] + '+'
    if not parts:
        return None
    mod = 0
    mod_labels = []
    key_token = parts[-1]
    for tok in parts[:-1]:
        t = tok.upper()
        if t in ('CTRL', 'CONTROL'):
            if not (mod & MOD_CONTROL):
                mod |= MOD_CONTROL
                mod_labels.append('Ctrl')
        elif t == 'ALT':
            if not (mod & MOD_ALT):
                mod |= MOD_ALT
                mod_labels.append('Alt')
        elif t == 'SHIFT':
            if not (mod & MOD_SHIFT):
                mod |= MOD_SHIFT
                mod_labels.append('Shift')
        elif t in ('WIN', 'META', 'SUPER'):
            if not (mod & MOD_WIN):
                mod |= MOD_WIN
                mod_labels.append('Win')
        else:
            return None
    ku = key_token.upper()
    is_ext_fkey = bool(_EXT_FKEY_RE.fullmatch(ku))
    if not key_token or (mod == 0 and not is_ext_fkey):
        return None
    if ku in _NAMED_VK_MAP:
        vk = _NAMED_VK_MAP[ku]
        if ku in ('[', ']', '=', '-', ',', '.', ';', '/', '\\'):
            vk = _resolve_unshifted_vk(ku, vk)
        key_lbl = key_token if len(key_token) == 1 else ku.title()
    elif len(ku) == 1 and 'A' <= ku <= 'Z':
        vk = ord(ku)
        key_lbl = ku
    elif len(ku) == 1 and '0' <= ku <= '9':
        vk = ord(ku)
        key_lbl = ku
    elif _FKEY_RE.fullmatch(ku):
        vk = 0x70 + (int(ku[1:]) - 1)
        key_lbl = ku
    else:
        return None
    return mod, vk, '+'.join(mod_labels + [key_lbl])


WM_INPUTLANGCHANGE = 0x0051


class _HotKeyMessageWindow(QWidget):
    """Dedicated hidden top-level tool HWND for RegisterHotKey, WTS session, and TaskbarCreated delivery."""
    def __init__(self, manager):
        super().__init__(None)
        self._manager = manager
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self._wts_registered = False
        self._wts_hwnd = None
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            hwnd = int(self.winId())
            if hwnd and _user32.IsWindow(hwnd) and _wtsapi32 is not None:
                try:
                    self._wts_registered = bool(_wtsapi32.WTSRegisterSessionNotification(hwnd, 0))
                    if self._wts_registered:
                        self._wts_hwnd = hwnd
                except Exception:
                    self._wts_registered = False
                    self._wts_hwnd = None

    def _rebind_wts(self):
        if sys.platform != "win32" or _wtsapi32 is None or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if self._wts_registered and self._wts_hwnd and _user32.IsWindow(self._wts_hwnd):
            try:
                _wtsapi32.WTSUnRegisterSessionNotification(self._wts_hwnd)
            except Exception:
                pass
        self._wts_registered = False
        self._wts_hwnd = None
        hwnd = _valid_hwnd(self)
        if hwnd:
            try:
                self._wts_registered = bool(_wtsapi32.WTSRegisterSessionNotification(hwnd, 0))
                if self._wts_registered:
                    self._wts_hwnd = hwnd
            except Exception:
                self._wts_registered = False
                self._wts_hwnd = None

    def closeEvent(self, event):
        if self._wts_registered and _wtsapi32 is not None:
            hwnd = self._wts_hwnd or _valid_hwnd(self)
            if hwnd and _user32.IsWindow(hwnd):
                try:
                    _wtsapi32.WTSUnRegisterSessionNotification(hwnd)
                except Exception:
                    pass
            self._wts_registered = False
            self._wts_hwnd = None
        super().closeEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WinIdChange:
            self._manager._rebind_hwnd()
        super().changeEvent(event)

    def nativeEvent(self, event_type, message):
        if message and event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and self._manager._dispatch_hotkey(int(msg.wParam)):
                return True, 0
            if msg.message == WM_INPUTLANGCHANGE:
                self._manager._refresh_dynamic_layout_keys()
            elif (_WM_TASKBAR_CREATED and msg.message == _WM_TASKBAR_CREATED) or (
                msg.message == WM_WTSSESSION_CHANGE and int(msg.wParam) == WTS_SESSION_UNLOCK
            ):
                self._manager._reregister_all()
                coord = getattr(self._manager, 'coordinator', None)
                if coord is not None and hasattr(coord, 'enforce_z_order'):
                    QTimer.singleShot(0, coord.enforce_z_order)
        return False, 0


class Win32HotKeyManager(QAbstractNativeEventFilter):
    """
    Native Win32 Global Hotkey Manager using RegisterHotKey / WM_HOTKEY.
    Supports user-remappable bindings, safe vs global tool tiers, conflict reporting,
    session-unlock re-registration, and zero-overhead per-app pause for excluded executables.
    """
    def __init__(self, coordinator):
        super().__init__()
        self.coordinator = coordinator
        self.registered = {}          # hotkey_id -> (mod, vk, callback)
        self.global_hotkeys = {}      # hotkey_id -> (mod, vk, callback, allow_repeat, label)
        self.canvas_visible_hotkeys = {}  # hotkey_id -> (mod, vk, callback, allow_repeat, label)
        self.scoped_hotkeys = {}      # hotkey_id -> (mod, vk, callback, allow_repeat, label)
        self.failed_hotkeys = {}      # hotkey_id -> (label, err)
        self._dynamic_vk_specs = {}   # hotkey_id -> (ch, fallback_vk, is_global)
        self._ink_visible = True
        self._scoped_active = False
        self._app_paused = False
        self._excluded_apps = set()
        self._last_fg_hwnd = None
        self._last_fg_hkl = _get_foreground_hkl()
        self._warned_failed_ids = set()
        self._input_diag_callback = None
        self._msg_window = _HotKeyMessageWindow(self)
        hwnd = int(self._msg_window.winId())
        self._hwnd = hwnd if (sys.platform == "win32" and hwnd and _user32.IsWindow(hwnd)) else None
        self._fg_timer = QTimer(self._msg_window)
        self._fg_timer.setInterval(300)
        self._fg_timer.timeout.connect(self._check_foreground_app)

    def _active_hwnd(self):
        """Return target HWND, or False if offscreen / native message window already destroyed."""
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return False
        if self._hwnd and _user32.IsWindow(self._hwnd):
            return self._hwnd
        return False

    def _reregister_all(self):
        hwnd = self._active_hwnd()
        if hwnd is not False:
            for hid in list(self.registered.keys()):
                _user32.UnregisterHotKey(hwnd, hid)
        self.registered.clear()
        self.failed_hotkeys.clear()
        for hid, (mod, vk, cb, allow_repeat, label) in list(self.global_hotkeys.items()):
            ok, err = self._register_os_hotkey(hid, mod, vk, allow_repeat=allow_repeat)
            if ok:
                self.registered[hid] = (mod, vk, cb)
            else:
                self.failed_hotkeys[hid] = (label, err)
                self._report_hotkey_failure(hid, label, err)
        if self._ink_visible:
            for hid in list(self.canvas_visible_hotkeys):
                self._activate_canvas_visible_single(hid)
        if self._scoped_active and not self._app_paused:
            for hid in list(self.scoped_hotkeys):
                self._activate_scoped_single(hid)

    def _rebind_hwnd(self):
        if getattr(self, '_msg_window', None) is None:
            return
        new_hwnd = int(self._msg_window.winId())
        old_hwnd = self._hwnd
        if new_hwnd == old_hwnd:
            return
        if old_hwnd and _user32.IsWindow(old_hwnd):
            for hotkey_id in list(self.registered.keys()):
                _user32.UnregisterHotKey(old_hwnd, hotkey_id)
        self.registered.clear()
        self.failed_hotkeys.clear()
        self._hwnd = new_hwnd if (sys.platform == "win32" and new_hwnd and _user32.IsWindow(new_hwnd)) else None
        if not self._hwnd:
            return
        self._msg_window._rebind_wts()
        self._reregister_all()

    def _check_foreground_app(self):
        if sys.platform != "win32" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return
        if self._dynamic_vk_specs:
            cur_hkl = _get_foreground_hkl()
            if cur_hkl is not None and cur_hkl != getattr(self, '_last_fg_hkl', None):
                self._last_fg_hkl = cur_hkl
                self._refresh_dynamic_layout_keys()
        if not self._excluded_apps:
            return
        fg = _user32.GetForegroundWindow()
        fg_int = int(fg) if fg else 0
        if fg_int == self._last_fg_hwnd:
            return
        self._last_fg_hwnd = fg_int
        exe = _get_hwnd_exe_name(fg)
        should_pause = bool(exe and exe in self._excluded_apps)
        if should_pause != self._app_paused:
            self._app_paused = should_pause
            self._sync_scoped_os_state()

    def _sync_scoped_os_state(self):
        want_active = bool(self._scoped_active and not self._app_paused)
        hwnd = self._active_hwnd()
        if want_active:
            for hotkey_id in self.scoped_hotkeys:
                self._activate_scoped_single(hotkey_id)
        else:
            for hotkey_id in self.scoped_hotkeys:
                if hotkey_id in self.registered:
                    if hwnd is not False:
                        _user32.UnregisterHotKey(hwnd, hotkey_id)
                    del self.registered[hotkey_id]

    def _refresh_dynamic_layout_keys(self):
        hwnd = self._active_hwnd()
        for hid, (ch, fallback_vk, tier_rule) in list(self._dynamic_vk_specs.items()):
            new_vk = _resolve_unshifted_vk(ch, fallback_vk)
            if tier_rule is True:
                table = self.global_hotkeys
            elif tier_rule == 'canvas_visible':
                table = self.canvas_visible_hotkeys
            else:
                table = self.scoped_hotkeys
            spec = table.get(hid)
            if not spec:
                continue
            mod, old_vk, cb, allow_repeat, label = spec
            if old_vk == new_vk and hid in self.registered:
                continue
            table[hid] = (mod, new_vk, cb, allow_repeat, label)
            if hid in self.registered and hwnd is not False:
                _user32.UnregisterHotKey(hwnd, hid)
                del self.registered[hid]
            if tier_rule is True:
                self.register_global(hid, mod, new_vk, cb, allow_repeat=allow_repeat, label=label)
            elif tier_rule == 'canvas_visible' and self._ink_visible:
                self._activate_canvas_visible_single(hid)
            elif self._scoped_active and not self._app_paused:
                self._activate_scoped_single(hid)

    def probe_conflict(self, hotkey_id, mod, vk, allow_repeat=False):
        """Dry-run RegisterHotKey probe for inactive/paused shortcuts so Settings never hides conflicts."""
        if hotkey_id in self.registered or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return 0
        hwnd = self._active_hwnd()
        if hwnd is False:
            return 0
        probe_id = 0x7000 + int(hotkey_id)
        flags = mod if allow_repeat else (mod | MOD_NOREPEAT)
        if _user32.RegisterHotKey(hwnd, probe_id, flags, vk):
            _user32.UnregisterHotKey(hwnd, probe_id)
            return 0
        err = ctypes.get_last_error()
        if not allow_repeat:
            if _user32.RegisterHotKey(hwnd, probe_id, mod, vk):
                _user32.UnregisterHotKey(hwnd, probe_id)
                return 0
            err = ctypes.get_last_error()
        return err

    def _register_os_hotkey(self, hotkey_id, mod, vk, allow_repeat=False):
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return True, 0
        hwnd = self._active_hwnd()
        if hwnd is False:
            return False, 0
        attempts = [mod] if allow_repeat else [mod | MOD_NOREPEAT, mod]
        last_err = 0
        for flags in attempts:
            if _user32.RegisterHotKey(hwnd, hotkey_id, flags, vk):
                return True, 0
            last_err = ctypes.get_last_error()
        return False, last_err

    def _report_hotkey_failure(self, hotkey_id, label, err):
        self.failed_hotkeys[hotkey_id] = (label, err)
        if hotkey_id in self._warned_failed_ids:
            return
        self._warned_failed_ids.add(hotkey_id)
        desc = label or f"hotkey #{hotkey_id}"
        if err == ERROR_HOTKEY_ALREADY_REGISTERED:
            msg = f"Shortcut {desc} is already in use by another app. Remap in Tray → Settings & Shortcuts."
        else:
            msg = f"Failed to register shortcut {desc} (Win32 error {err})."
        _logger.warning("%s", msg)
        if label:
            tray = getattr(self.coordinator, 'tray', None)
            if tray and tray.isVisible():
                try:
                    tray.showMessage("Pen 11 Shortcut Conflict", msg, QSystemTrayIcon.MessageIcon.Warning, 4000)
                except Exception:
                    pass

    def _dispatch_hotkey(self, hotkey_id):
        info = self.registered.get(hotkey_id)
        if not info:
            return False
        diag_cb = getattr(self, '_input_diag_callback', None)
        if diag_cb is not None:
            try:
                diag_cb(f"HOTKEY id={hotkey_id} vk={info[1]:#x} mod={info[0]:#x}")
            except Exception:
                pass
        callback = info[2]
        try:
            callback()
        except Exception:
            _logger.exception("Error executing hotkey %s", hotkey_id)
        return True

    def register_global(self, hotkey_id, mod, vk, callback, allow_repeat=False, label=None):
        """Always active globally across the system."""
        self.global_hotkeys[hotkey_id] = (mod, vk, callback, allow_repeat, label)
        ok, err = self._register_os_hotkey(hotkey_id, mod, vk, allow_repeat=allow_repeat)
        if ok:
            self.registered[hotkey_id] = (mod, vk, callback)
            self.failed_hotkeys.pop(hotkey_id, None)
        else:
            self._report_hotkey_failure(hotkey_id, label, err)

    def register_scoped(self, hotkey_id, mod, vk, callback, allow_repeat=False, label=None):
        """Only active while ink is visible, not in Cursor mode, and foreground app is not excluded."""
        self.scoped_hotkeys[hotkey_id] = (mod, vk, callback, allow_repeat, label)
        if self._scoped_active and not self._app_paused:
            self._activate_scoped_single(hotkey_id)

    def _activate_scoped_single(self, hotkey_id):
        if hotkey_id not in self.registered and hotkey_id in self.scoped_hotkeys:
            mod, vk, callback, allow_repeat, label = self.scoped_hotkeys[hotkey_id]
            ok, err = self._register_os_hotkey(hotkey_id, mod, vk, allow_repeat=allow_repeat)
            if ok:
                self.registered[hotkey_id] = (mod, vk, callback)
                self.failed_hotkeys.pop(hotkey_id, None)
            else:
                self._report_hotkey_failure(hotkey_id, label, err)

    def register_canvas_visible(self, hotkey_id, mod, vk, callback, allow_repeat=False, label=None):
        """Active whenever the canvas is visible (including Cursor Mode), disabled while hidden."""
        self.canvas_visible_hotkeys[hotkey_id] = (mod, vk, callback, allow_repeat, label)
        if self._ink_visible:
            self._activate_canvas_visible_single(hotkey_id)

    def _activate_canvas_visible_single(self, hotkey_id):
        if hotkey_id not in self.registered and hotkey_id in self.canvas_visible_hotkeys:
            mod, vk, callback, allow_repeat, label = self.canvas_visible_hotkeys[hotkey_id]
            ok, err = self._register_os_hotkey(hotkey_id, mod, vk, allow_repeat=allow_repeat)
            if ok:
                self.registered[hotkey_id] = (mod, vk, callback)
                self.failed_hotkeys.pop(hotkey_id, None)
            else:
                self._report_hotkey_failure(hotkey_id, label, err)

    def set_ink_visible(self, visible):
        want = bool(visible)
        if self._ink_visible == want:
            return
        self._ink_visible = want
        hwnd = self._active_hwnd()
        if want:
            for hid in list(self.canvas_visible_hotkeys):
                self._activate_canvas_visible_single(hid)
        else:
            for hid in list(self.canvas_visible_hotkeys):
                if hid in self.registered:
                    if hwnd is not False:
                        _user32.UnregisterHotKey(hwnd, hid)
                    del self.registered[hid]

    def set_scoped_enabled(self, enabled):
        if self._scoped_active == bool(enabled):
            return
        self._scoped_active = bool(enabled)
        if self._scoped_active and self._dynamic_vk_specs and sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            cur_hkl = _get_foreground_hkl()
            if cur_hkl is not None and cur_hkl != getattr(self, '_last_fg_hkl', None):
                self._last_fg_hkl = cur_hkl
                self._refresh_dynamic_layout_keys()
        self._sync_scoped_os_state()

    def apply_config(self, bindings, global_tool_hotkeys=True, excluded_apps=()):
        """Hot-reload bindings, global/safe tier policy, and per-app exclusions without restart."""
        hwnd = self._active_hwnd()
        for hid in list(self.registered.keys()):
            if hwnd is not False:
                _user32.UnregisterHotKey(hwnd, hid)
        self.registered.clear()
        self.global_hotkeys.clear()
        self.canvas_visible_hotkeys.clear()
        self.scoped_hotkeys.clear()
        self.failed_hotkeys.clear()
        self._dynamic_vk_specs.clear()
        self._warned_failed_ids.clear()

        self._excluded_apps = {a.strip().lower() for a in (excluded_apps or ()) if a and a.strip()}
        self._last_fg_hwnd = None
        if not self._excluded_apps:
            self._app_paused = False

        signals = self.coordinator.signals
        # Defer quit via QTimer(0) so nativeEvent never destroys _msg_window synchronously
        callbacks = {
            'pen': signals.switch_pen.emit,
            'highlighter': signals.switch_highlighter.emit,
            'eraser': signals.switch_eraser.emit,
            'select': signals.switch_select.emit,
            'cursor_toggle': signals.toggle_cursor_mode.emit,
            'visibility_toggle': signals.toggle_visibility.emit,
            'quit': lambda: QTimer.singleShot(0, signals.exit_app.emit),
            'undo': signals.undo.emit,
            'redo': signals.redo.emit,
            'redo_alt': signals.redo.emit,
            'clear': signals.clear_screen.emit,
            'size_up': signals.increment_size.emit,
            'size_down': signals.decrement_size.emit,
            'palette': signals.toggle_color_palette.emit,
            'background': signals.toggle_background.emit,
        }

        for hid, action_key, _name, tier_rule, allow_repeat, dyn_ch in HOTKEY_SPECS:
            raw_chord = (bindings or {}).get(action_key, DEFAULT_HOTKEY_BINDINGS[action_key])
            parsed = parse_hotkey_string(raw_chord)
            if parsed is None:
                continue
            mod, vk, label = parsed
            is_global = True if tier_rule is True else (bool(global_tool_hotkeys) if tier_rule == 'tool_toggle' else False)
            if dyn_ch and label.endswith(f'+{dyn_ch}'):
                self._dynamic_vk_specs[hid] = (dyn_ch, _NAMED_VK_MAP.get(dyn_ch, vk), tier_rule if tier_rule in (True, 'canvas_visible') else is_global)
            cb = callbacks[action_key]
            if tier_rule == 'canvas_visible':
                self.register_canvas_visible(hid, mod, vk, cb, allow_repeat=allow_repeat, label=label)
            elif is_global:
                self.register_global(hid, mod, vk, cb, allow_repeat=allow_repeat, label=label)
            else:
                self.register_scoped(hid, mod, vk, cb, allow_repeat=allow_repeat, label=label)

        if (self._excluded_apps or self._dynamic_vk_specs) and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self._fg_timer.start()
        elif getattr(self, '_fg_timer', None) is not None:
            try:
                self._fg_timer.stop()
            except RuntimeError:
                pass

    def unregister_all(self):
        fg_timer = getattr(self, '_fg_timer', None)
        if fg_timer is not None:
            try:
                fg_timer.stop()
            except RuntimeError:
                pass
        hwnd = self._active_hwnd()
        for hotkey_id in list(self.registered.keys()):
            if hwnd is not False:
                _user32.UnregisterHotKey(hwnd, hotkey_id)
        self.registered.clear()
        self.global_hotkeys.clear()
        self.canvas_visible_hotkeys.clear()
        self.scoped_hotkeys.clear()
        self.failed_hotkeys.clear()
        self._scoped_active = False
        self._hwnd = None
        if getattr(self, '_msg_window', None) is not None:
            try:
                self._msg_window.close()
                self._msg_window.deleteLater()
            except Exception:
                pass
            self._msg_window = None

    def nativeEventFilter(self, event_type, message):
        # Compatibility shim used by tests; live WM_HOTKEY uses _HotKeyMessageWindow.nativeEvent
        if message and event_type == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY:
                msg_hwnd = int(msg.hWnd) if msg.hWnd else 0
                if self._hwnd is None or msg_hwnd in (0, self._hwnd):
                    if self._dispatch_hotkey(int(msg.wParam)):
                        return True, 0
        return False, 0


class _InputMonitorDialog(QDialog):
    """Lightweight opt-in live diagnostic viewer for foreground exe, ex-style flags, hotkeys, and tablet/mouse events."""
    def __init__(self, coordinator, parent=None):
        super().__init__(parent)
        self.coordinator = coordinator
        self.setWindowTitle("Pen 11 — Input Monitor")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(520, 320)
        self.setStyleSheet(HELP_WINDOW_STYLESHEET + """
            QDialog { background-color: #F5E8D5; color: #2B2113; }
            QPlainTextEdit { background: #FAF1E4; border: 1px solid #CBB692; border-radius: 6px; font-family: Consolas, monospace; font-size: 11px; color: #2B2113; }
            QPushButton { background: #E6D5B8; border: 1px solid #CBB692; border-radius: 6px; padding: 4px 10px; font-size: 12px; color: #2B2113; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        self.lbl_state = QLabel("", self)
        self.lbl_state.setWordWrap(True)
        lay.addWidget(self.lbl_state)
        self.txt_log = QPlainTextEdit(self)
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(80)
        lay.addWidget(self.txt_log, 1)
        row = QHBoxLayout()
        btn_clear = QPushButton("Clear", self)
        btn_close = QPushButton("Close", self)
        btn_clear.clicked.connect(self.txt_log.clear)
        btn_close.clicked.connect(self.close)
        row.addWidget(btn_clear)
        row.addStretch(1)
        row.addWidget(btn_close)
        lay.addLayout(row)

        self._poll = QTimer(self)
        self._poll.setInterval(300)
        self._poll.timeout.connect(self._update_status)

    def _start_monitoring(self):
        if not self._poll.isActive():
            self._poll.start()
        self._update_status()
        if getattr(self.coordinator, 'overlay', None) is not None:
            self.coordinator.overlay._input_diag_callback = self._log_line
        if getattr(self.coordinator, 'hotkey_mgr', None) is not None:
            self.coordinator.hotkey_mgr._input_diag_callback = self._log_line

    def _stop_monitoring(self):
        self._poll.stop()
        ov = getattr(self.coordinator, 'overlay', None)
        if ov is not None and ov._input_diag_callback == self._log_line:
            ov._input_diag_callback = None
        mgr = getattr(self.coordinator, 'hotkey_mgr', None)
        if mgr is not None and mgr._input_diag_callback == self._log_line:
            mgr._input_diag_callback = None

    def showEvent(self, event):
        super().showEvent(event)
        self._start_monitoring()

    def hideEvent(self, event):
        self._stop_monitoring()
        super().hideEvent(event)

    def _log_line(self, text):
        self.txt_log.appendPlainText(str(text))

    def _update_status(self):
        ov = getattr(self.coordinator, 'overlay', None)
        fg_exe = "(offscreen)"
        ex_str = ""
        if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            fg = _user32.GetForegroundWindow()
            if fg:
                pid = wintypes.DWORD(0)
                _user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                if pid.value == os.getpid():
                    fg_exe = "pen 11 (self)"
                else:
                    fg_exe = _get_hwnd_exe_name(fg) or "(none)"
            else:
                fg_exe = "(none)"
            hwnd = _valid_hwnd(ov) if ov is not None else None
            if hwnd:
                ex = _GetWindowLong(hwnd, GWL_EXSTYLE)
                ex_str = (
                    f" | NOACT={int(bool(ex & WS_EX_NOACTIVATE))}"
                    f" TRANSP={int(bool(ex & WS_EX_TRANSPARENT))}"
                    f" TOOL={int(bool(ex & 0x80))}"
                    f" APPWIN={int(bool(ex & 0x40000))}"
                    f" ELEV={int(_is_process_elevated())}"
                )
        tpm = int(bool(getattr(ov, 'tablet_foreground_mode', False)))
        mode_val = getattr(ov, 'mode', None)
        self.lbl_state.setText(f"FG={fg_exe} | TabletProfileMode={tpm} | mode={mode_val}{ex_str}")

    def closeEvent(self, event):
        self._stop_monitoring()
        super().closeEvent(event)


class SettingsAndShortcutsDialog(QDialog):
    """Warm Parchment settings & live shortcut manager dialog (conflict detection, tiers, tablet mode)."""
    def __init__(self, coordinator, parent=None):
        super().__init__(parent)
        self.coordinator = coordinator
        self.setWindowTitle("Pen 11 — Settings & Shortcuts")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(540, 560)
        self.setStyleSheet(HELP_WINDOW_STYLESHEET + """
            QDialog { background-color: #F5E8D5; color: #2B2113; }
            QCheckBox { font-size: 12px; color: #2B2113; spacing: 6px; }
            QLineEdit { background: #FAF1E4; border: 1px solid #CBB692; border-radius: 6px; padding: 4px 6px; font-size: 12px; color: #2B2113; }
            QComboBox { background: #FAF1E4; border: 1px solid #CBB692; border-radius: 6px; padding: 3px 6px; font-size: 12px; color: #2B2113; }
            QComboBox::drop-down { border: none; width: 18px; }
            QComboBox QAbstractItemView { background: #FAF1E4; color: #2B2113; selection-background-color: #D6C3A1; selection-color: #2B2113; }
            QPushButton { background: #E6D5B8; border: 1px solid #CBB692; border-radius: 6px; padding: 4px 10px; font-size: 12px; color: #2B2113; }
            QPushButton:hover { background: #D6C3A1; }
            QLabel#statusOk { color: #236B33; font-size: 11px; font-weight: 600; }
            QLabel#statusBad { color: #B42318; font-size: 11px; font-weight: 700; }
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        title = QLabel("Settings & Shortcuts", self)
        title.setObjectName("helpTitle")
        root.addWidget(title)

        self.chk_global_tools = QCheckBox("Keep Ctrl+1/2/3 & Ctrl+Q global in Cursor Mode (off = Safe Mode)", self)
        self.chk_tablet_fg = QCheckBox("Tablet Profile Mode — activate Pen 11 for Gaomon/Wacom/Huion per-app profiles", self)
        self.chk_scale_width = QCheckBox("Scale stroke width proportionally on Selection resize", self)
        root.addWidget(self.chk_global_tools)
        root.addWidget(self.chk_tablet_fg)
        root.addWidget(self.chk_scale_width)

        barrel_row = QGridLayout()
        barrel_row.setContentsMargins(0, 0, 0, 0)
        barrel_row.setHorizontalSpacing(8)
        barrel_row.setVerticalSpacing(4)
        self.cmb_btn1 = QComboBox(self)
        self.cmb_btn2 = QComboBox(self)
        for val, lbl in STYLUS_BARREL_ACTION_OPTIONS:
            self.cmb_btn1.addItem(lbl, val)
            self.cmb_btn2.addItem(lbl, val)
        barrel_row.addWidget(QLabel("Stylus Button 1 (Right / Barrel):", self), 0, 0)
        barrel_row.addWidget(self.cmb_btn1, 0, 1)
        barrel_row.addWidget(QLabel("Stylus Button 2 (Mid / Side 2):", self), 1, 0)
        barrel_row.addWidget(self.cmb_btn2, 1, 1)
        barrel_row.setColumnStretch(1, 1)
        root.addLayout(barrel_row)

        excl_row = QHBoxLayout()
        excl_row.addWidget(QLabel("Pause scoped hotkeys for:", self))
        self.txt_excluded = QLineEdit(self)
        self.txt_excluded.setPlaceholderText("e.g. excel.exe, code.exe, photoshop.exe")
        excl_row.addWidget(self.txt_excluded, 1)
        root.addLayout(excl_row)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget(scroll)
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 4, 4, 4)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        self._binding_edits = {}
        self._status_labels = {}
        for row, (hid, action_key, disp_name, tier_rule, _rep, _dc) in enumerate(HOTKEY_SPECS):
            lbl = QLabel(disp_name, body)
            edit = QLineEdit(body)
            edit.setPlaceholderText("Disabled (or e.g. F13–F24)")
            edit.setToolTip("Enter chord like Ctrl+1, Ctrl+Shift+2, or F13–F24 (standalone or with modifiers)")
            status = QLabel("", body)
            grid.addWidget(lbl, row, 0)
            grid.addWidget(edit, row, 1)
            grid.addWidget(status, row, 2)
            self._binding_edits[action_key] = (hid, tier_rule, edit)
            self._status_labels[action_key] = status
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        btn_reset = QPushButton("Reset Defaults", self)
        btn_monitor = QPushButton("Input Monitor...", self)
        btn_apply = QPushButton("Apply", self)
        btn_close = QPushButton("Close", self)
        btn_reset.clicked.connect(self._reset_defaults)
        btn_monitor.clicked.connect(self._open_input_monitor)
        btn_apply.clicked.connect(self._apply)
        btn_close.clicked.connect(self.close)
        btn_row.addWidget(btn_reset)
        btn_row.addWidget(btn_monitor)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_apply)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)
        self._input_monitor = None
        self._reset_t_fg_pending = False
        self.refresh_from_state()

    def _open_input_monitor(self):
        if self._input_monitor is None:
            self._input_monitor = _InputMonitorDialog(self.coordinator, self)
        self._input_monitor.show()
        self._input_monitor.raise_()
        self._input_monitor.activateWindow()

    def _reactivate_overlay_if_tablet(self):
        coord = self.coordinator
        if getattr(coord, '_quit_called', False):
            return
        ov = getattr(coord, 'overlay', None)
        if ov is not None and ov.isVisible() and ov._should_preserve_tablet_foreground():
            QTimer.singleShot(0, ov._activate_for_tablet_profile)

    def hideEvent(self, event):
        im = getattr(self, '_input_monitor', None)
        if im is not None and im.isVisible():
            im.hide()
        super().hideEvent(event)
        self._reactivate_overlay_if_tablet()

    def closeEvent(self, event):
        im = getattr(self, '_input_monitor', None)
        if im is not None:
            im.close()
        super().closeEvent(event)
        self._reactivate_overlay_if_tablet()

    def refresh_from_state(self):
        self._reset_t_fg_pending = False
        s = self.coordinator.settings
        self.chk_global_tools.setChecked(bool(s.get('global_tool_hotkeys')))
        ov = getattr(self.coordinator, 'overlay', None)
        self.chk_tablet_fg.setChecked(
            bool(ov.tablet_foreground_mode if ov is not None else s.get('tablet_foreground_mode'))
        )
        self.chk_scale_width.setChecked(bool(ov.scale_stroke_width if ov is not None else s.get('scale_stroke_width')))
        b1_idx = self.cmb_btn1.findData(s.get('stylus_button1_action'))
        self.cmb_btn1.setCurrentIndex(max(0, b1_idx))
        b2_idx = self.cmb_btn2.findData(s.get('stylus_button2_action'))
        self.cmb_btn2.setCurrentIndex(max(0, b2_idx))
        self.txt_excluded.setText(", ".join(s.get('hotkey_excluded_apps') or []))
        bindings = s.get('hotkey_bindings') or DEFAULT_HOTKEY_BINDINGS
        mgr = getattr(self.coordinator, 'hotkey_mgr', None)
        failed = getattr(mgr, 'failed_hotkeys', {}) if mgr else {}
        for action_key, (hid, tier_rule, edit) in self._binding_edits.items():
            edit.setText(bindings.get(action_key, DEFAULT_HOTKEY_BINDINGS[action_key]))
            lbl = self._status_labels[action_key]
            if not edit.text().strip():
                lbl.setObjectName("statusOk")
                lbl.setText("Disabled")
            elif hid in failed:
                lbl.setObjectName("statusBad")
                lbl.setText(f"Conflict ({failed[hid][1]})")
            else:
                probe_err = 0
                if mgr is not None and hid not in mgr.registered:
                    parsed = parse_hotkey_string(edit.text().strip())
                    if parsed is not None:
                        allow_rep = any(sp[0] == hid and sp[4] for sp in HOTKEY_SPECS)
                        probe_err = mgr.probe_conflict(hid, parsed[0], parsed[1], allow_repeat=allow_rep)
                if probe_err:
                    lbl.setObjectName("statusBad")
                    lbl.setText(f"Conflict ({probe_err})")
                elif tier_rule == 'canvas_visible':
                    lbl.setText("Canvas Open")
                    lbl.setObjectName("statusOk")
                else:
                    is_g = True if tier_rule is True else (self.chk_global_tools.isChecked() if tier_rule == 'tool_toggle' else False)
                    lbl.setText("Global" if is_g else "Scoped")
                    lbl.setObjectName("statusOk")
            lbl.style().unpolish(lbl)
            lbl.style().polish(lbl)

    def _reset_defaults(self):
        for action_key, (_hid, _tier, edit) in self._binding_edits.items():
            edit.setText(DEFAULT_HOTKEY_BINDINGS[action_key])
        self.chk_global_tools.setChecked(True)
        self.chk_tablet_fg.setChecked(False)
        self._reset_t_fg_pending = True
        self.chk_scale_width.setChecked(False)
        self.cmb_btn1.setCurrentIndex(max(0, self.cmb_btn1.findData('hold_eraser')))
        self.cmb_btn2.setCurrentIndex(max(0, self.cmb_btn2.findData('undo')))
        self.txt_excluded.clear()

    def _apply(self):
        new_bindings = {}
        seen = {}
        for action_key, (_hid, _tier, edit) in self._binding_edits.items():
            text = edit.text().strip()
            if text:
                parsed = parse_hotkey_string(text)
                if parsed is None:
                    QMessageBox.warning(self, "Invalid Shortcut", f"'{text}' is not a valid shortcut chord.")
                    return
                canon_key = (parsed[0], parsed[1])
                if canon_key in seen:
                    QMessageBox.warning(self, "Duplicate Shortcut", f"'{parsed[2]}' is assigned twice ({seen[canon_key]} & {action_key}).")
                    return
                seen[canon_key] = action_key
                new_bindings[action_key] = parsed[2]
            else:
                new_bindings[action_key] = ""

        excl = [x.strip().lower() for x in self.txt_excluded.text().split(',') if x.strip()]
        g_tools = self.chk_global_tools.isChecked()
        t_fg = self.chk_tablet_fg.isChecked()
        scale_w = self.chk_scale_width.isChecked()
        b1_act = self.cmb_btn1.currentData() or 'hold_eraser'
        b2_act = self.cmb_btn2.currentData() or 'undo'

        pending = getattr(self.coordinator, '_pending_settings', None)
        if isinstance(pending, dict):
            pending.pop('tablet_foreground_mode', None)
            pending.pop('tablet_foreground_mode_explicit', None)
        ov = getattr(self.coordinator, 'overlay', None)
        prev_t_fg = bool(ov.tablet_foreground_mode if ov is not None else self.coordinator.settings.get('tablet_foreground_mode'))
        if getattr(self, '_reset_t_fg_pending', False) and not t_fg:
            t_fg_explicit = False
            persisted_t_fg = False
        else:
            t_fg_explicit = bool(self.coordinator.settings.get('tablet_foreground_mode_explicit')) or (t_fg != prev_t_fg)
            persisted_t_fg = t_fg if t_fg_explicit else bool(self.coordinator.settings.get('tablet_foreground_mode'))
        self.coordinator.settings.set_many({
            'hotkey_bindings': new_bindings,
            'global_tool_hotkeys': g_tools,
            'tablet_foreground_mode': persisted_t_fg,
            'tablet_foreground_mode_explicit': t_fg_explicit,
            'scale_stroke_width': scale_w,
            'stylus_button1_action': b1_act,
            'stylus_button2_action': b2_act,
            'hotkey_excluded_apps': excl,
        }, sync=True)
        self.coordinator.overlay.set_scale_stroke_width(scale_w)
        self.coordinator.overlay.set_tablet_foreground_mode(t_fg, activate=False)
        self.coordinator.overlay.set_stylus_button_actions(b1_act, b2_act)
        if getattr(self.coordinator, 'tray', None):
            self.coordinator.tray.sync_scale_stroke_width(scale_w)
            self.coordinator.tray.sync_tablet_foreground_mode(t_fg)
        if getattr(self.coordinator, 'hotkey_mgr', None):
            self.coordinator.hotkey_mgr.apply_config(
                self.coordinator.settings.get('hotkey_bindings'),
                g_tools,
                self.coordinator.settings.get('hotkey_excluded_apps'),
            )
        hw = getattr(self.coordinator, 'help_window', None)
        if hw is not None and (hw.isVisible() or getattr(hw, '_fade_state', 0) != 0):
            hw.refresh_shortcuts(self.coordinator.settings, getattr(self.coordinator, 'hotkey_mgr', None))
        self.refresh_from_state()


def setup_global_shortcuts(coordinator):
    mgr = Win32HotKeyManager(coordinator)
    settings = getattr(coordinator, 'settings', None)
    bindings = settings.get('hotkey_bindings') if settings else DEFAULT_HOTKEY_BINDINGS
    g_tools = bool(settings.get('global_tool_hotkeys')) if settings else True
    excl = settings.get('hotkey_excluded_apps') if settings else []
    mgr.apply_config(bindings, global_tool_hotkeys=g_tools, excluded_apps=excl)

    # _HotKeyMessageWindow.nativeEvent handles all RegisterHotKey delivery directly without global QAbstractNativeEventFilter overhead
    coordinator.hotkey_mgr = mgr
    coordinator.overlay.hotkey_mgr = mgr

    init_vis = bool(getattr(coordinator.overlay, 'ink_visible', True))
    init_scoped = bool(init_vis and getattr(coordinator.overlay, 'mode', None) != ToolMode.CURSOR)
    mgr.set_ink_visible(init_vis)
    mgr.set_scoped_enabled(init_scoped)


# ── App Coordinator ──

class MainAppCoordinator(QObject):
    def __init__(self):
        super().__init__()
        self.signals = ShortcutSignals()
        self.settings = SettingsManager()
        self._instance_guard = None

        self.tray = AppSystemTray(self.signals)
        self.tray.show()

        self.overlay = OverlayWindow(self.signals)
        self.overlay._z_order_callback = self.enforce_z_order
        self.overlay._panel_owner_callback = self._bind_floating_owners
        self.overlay._unexpected_close_callback = self._on_overlay_unexpected_close

        # Unparented floating UI panels so hiding OverlayWindow does not hide the toolbar
        self.toolbar = ToolbarWindow(self.signals, None)
        tb_sh = self.toolbar.sizeHint()
        self.toolbar.resize(tb_sh.width(), tb_sh.height())
        self.toolbar.main_coordinator = self
        screen_rect = _safe_screen_rect(available=True)
        self.toolbar.move(screen_rect.right() - max(100, tb_sh.width() + 20), screen_rect.top() + 20)

        self.color_palette = FloatingColorPalette(self.signals, None)
        self.color_palette.toolbar = self.toolbar
        self.color_palette.resize(150, 150)
        self.color_palette.hide()

        self.help_window = FloatingHelpWindow(self.signals, None)
        self.help_window.hide()
        self.settings_dialog = None

        # Connect toggle signals
        self.signals.toggle_color_palette.connect(self.toggle_color_palette)
        self.signals.toggle_help.connect(self.toggle_help)
        self.signals.open_settings_dialog.connect(self.open_settings_dialog)
        self.signals.toolbar_moved.connect(self._sync_toolboxes_position)
        self.signals.dismiss_transient_flyouts.connect(self._dismiss_transient_flyouts)
        self.signals.exit_app.connect(self._quit_app)

        # Palette persistence state
        self._palette_was_visible = False

        # Canvas visibility: save/close sub-panels immediately
        self.signals.visibility_changed.connect(self._on_canvas_visibility_changed)
        # Toolbar expansion done: NOW restore palette (correct order)
        self.signals.toolbar_expanded.connect(self._on_toolbar_expanded)

        # Auto-hide popup menus (NOT color palette) and sync swatch indicator when selecting tools
        self.signals.switch_pen.connect(lambda: self._on_tool_switched('pen'))
        self.signals.switch_highlighter.connect(lambda: self._on_tool_switched('highlighter'))
        self.signals.switch_eraser.connect(lambda: self._on_tool_switched('eraser'))
        self.signals.switch_shape.connect(lambda _s: self._on_tool_switched('shape'))
        self.signals.switch_select.connect(lambda: self._on_tool_switched('select'))
        self.signals.switch_cursor.connect(lambda: self._on_tool_switched('cursor'))

        # Auto-save settings when they change (size_changed already fires after every resize step/menu)
        self._pending_settings = {}
        self._settings_timer = QTimer(self)
        self._settings_timer.setSingleShot(True)
        self._settings_timer.timeout.connect(self._flush_pending_settings)
        self.signals.change_pen_size.connect(lambda s: self._queue_setting('pen_size', s))
        self.signals.change_highlighter_size.connect(lambda s: self._queue_setting('highlighter_size', s))
        self.signals.change_eraser_size.connect(lambda s: self._queue_setting('eraser_size', s))
        self.signals.change_color.connect(self._save_color)
        self.signals.switch_shape.connect(lambda s: self._queue_setting('current_shape', s))
        self.signals.size_changed.connect(self._save_current_sizes)
        self.signals.toggle_scale_stroke_width.connect(lambda enabled: self._queue_setting('scale_stroke_width', bool(enabled)))
        self.signals.toggle_tablet_foreground_mode.connect(self._on_toggle_tablet_foreground_mode)

        # Apply saved settings BEFORE showing windows so toolbar never jumps on startup
        self._apply_saved_settings()
        self.overlay.show()
        self.toolbar.show()
        self._bind_floating_owners()

        setup_global_shortcuts(self)
        self.enforce_z_order()
        if self.overlay._should_preserve_tablet_foreground():
            self.overlay._activate_for_tablet_profile()

    def _on_toggle_tablet_foreground_mode(self, enabled):
        val = bool(enabled)
        pending = getattr(self, '_pending_settings', None)
        if isinstance(pending, dict):
            pending.pop('tablet_foreground_mode', None)
            pending.pop('tablet_foreground_mode_explicit', None)
        self.settings.set_many({
            'tablet_foreground_mode': val,
            'tablet_foreground_mode_explicit': True,
        }, sync=False)
        dlg = getattr(self, 'settings_dialog', None)
        if dlg is not None and dlg.isVisible():
            dlg._reset_t_fg_pending = False
            dlg.chk_tablet_fg.setChecked(val)

    def _bind_floating_owners(self):
        """Bind Win32 GWLP_HWNDPARENT of floating panels to OverlayWindow so they stay strictly above it."""
        ov = getattr(self, 'overlay', None)
        if ov is None or getattr(self, '_quit_called', False):
            return
        tb = getattr(self, 'toolbar', None)
        panels = [
            tb,
            getattr(self, 'color_palette', None),
            getattr(self, 'help_window', None),
            getattr(tb, 'shape_menu', None),
            getattr(tb, '_size_feedback', None),
            FadeTooltip.active_instance(),
        ]
        for m in getattr(tb, '_size_menus', ()) or ():
            panels.append(m)
        for panel in panels:
            if panel is not None:
                _set_win32_owner(panel, ov)

    def _on_overlay_unexpected_close(self):
        if not getattr(self, '_quit_called', False):
            QTimer.singleShot(0, self._quit_app)

    def _apply_saved_settings(self):
        """Restore all saved settings from disk."""
        s = self.settings

        # Restore sizes
        self.overlay.pen_size = s.get('pen_size')
        self.overlay.highlighter_size = s.get('highlighter_size')
        self.overlay.eraser_size = s.get('eraser_size')

        # Restore colors
        self.overlay.pen_color = QColor(s.get('pen_color'))
        self.overlay.highlighter_color = QColor(s.get('highlighter_color'))

        # Restore shape type & toolbar button icon
        saved_shape = s.get('current_shape')
        self.overlay.current_shape = saved_shape
        self.toolbar.sync_shape_icon(saved_shape)

        # Restore selection stroke width scaling & tablet profile preferences
        scale_w = bool(s.get('scale_stroke_width'))
        self.overlay.scale_stroke_width = scale_w
        tablet_fg = bool(s.get('tablet_foreground_mode'))
        if (
            not tablet_fg
            and not bool(s.get('tablet_foreground_mode_explicit'))
            and _has_running_tablet_driver()
        ):
            tablet_fg = True
            _logger.info("Auto-enabled Tablet Profile Mode (detected running tablet driver).")
        self.overlay.set_tablet_foreground_mode(tablet_fg)
        self.overlay.set_stylus_button_actions(
            s.get('stylus_button1_action'),
            s.get('stylus_button2_action'),
        )
        if hasattr(self, 'tray') and self.tray:
            self.tray.sync_scale_stroke_width(scale_w)
            self.tray.sync_tablet_foreground_mode(tablet_fg)

        self.toolbar._apply_viewport_density()
        # Restore toolbar position validated against availableGeometry (prevents taskbar overlap/startup jump)
        tx = s.get('toolbar_x')
        ty = s.get('toolbar_y')
        if tx is not None and ty is not None:
            screen_rect = _safe_screen_rect(available=True)
            if screen_rect.contains(QPoint(tx, ty)):
                self.toolbar.move(tx, ty)
        self._clamp_to_screen(self.toolbar)

        # Refresh cursor & palette swatch indicator
        self.overlay._update_cursor()
        saved_pen_color = s.get('pen_color')
        if saved_pen_color and hasattr(self, 'color_palette') and self.color_palette:
            self.color_palette._sync_color_selection(saved_pen_color)

    def _save_color(self, hex_color):
        """Save the color to the correct key based on current mode."""
        mode = self.overlay.mode
        if mode == ToolMode.SELECT:
            # Recoloring a selected stroke — don't overwrite pen/highlighter saved color
            return
        if mode == ToolMode.HIGHLIGHTER:
            self._queue_setting('highlighter_color', hex_color)
        else:
            self._queue_setting('pen_color', hex_color)

    def _queue_setting(self, key, value):
        self._pending_settings[key] = value
        self._settings_timer.start(250)

    def _flush_pending_settings(self):
        if self._pending_settings:
            self.settings.set_many(self._pending_settings)
            self._pending_settings.clear()

    def _save_current_sizes(self, *_args):
        """Save all sizes after an increment/decrement."""
        for key, value in (
            ('pen_size', self.overlay.pen_size),
            ('highlighter_size', self.overlay.highlighter_size),
            ('eraser_size', self.overlay.eraser_size),
        ):
            self._queue_setting(key, value)

    def _save_toolbar_position(self):
        """Save the toolbar's current screen position."""
        pos = self.toolbar.pos()
        updates = {'toolbar_x': pos.x(), 'toolbar_y': pos.y()}
        self._flush_pending_settings()
        self.settings.set_many(updates)

    def toggle_help(self):
        """Toggle the floating instructions and shortcuts help window cleanly without stealing focus."""
        if self.help_window._fade_state in (1, 2):
            self.help_window.fade_out(120)
            return

        self.signals.dismiss_transient_flyouts.emit()
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.hide_immediately()
        self.toolbar.hide_size_feedback()

        if (
            self.color_palette._fade_state in (1, 2)
            and not getattr(self.color_palette, 'is_detached', False)
        ):
            self.color_palette.fade_out(120)

        anchor_screen = self.toolbar.screen() or QApplication.primaryScreen()
        self.help_window.refresh_shortcuts(self.settings, getattr(self, 'hotkey_mgr', None))
        self.help_window.prepare_for_screen(anchor_screen)
        pos = FloatingPanel._smart_position(self.help_window, self.toolbar, prefer_left=True, gap=8)
        self.help_window.move(pos)
        self._clamp_to_screen(self.help_window)
        self.help_window.fade_in(160)
        self._bind_floating_owners()
        self.enforce_z_order()

    def open_settings_dialog(self):
        if self.settings_dialog is None:
            self.settings_dialog = SettingsAndShortcutsDialog(self)
        self.settings_dialog.refresh_from_state()
        self.settings_dialog.show()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def _clamp_all_panels(self, *_args):
        for panel in (getattr(self, 'toolbar', None), getattr(self, 'color_palette', None), getattr(self, 'help_window', None)):
            if panel is not None:
                self._clamp_to_screen(panel)

    def enforce_z_order(self):
        """Keep OverlayWindow topmost and floating UI panels stacked above top-to-bottom without stealing focus."""
        self._bind_floating_owners()
        tb = getattr(self, 'toolbar', None)
        layers_top_down = [
            getattr(getattr(self, 'settings_dialog', None), '_input_monitor', None),
            getattr(self, 'settings_dialog', None),
            getattr(getattr(self, 'tray', None), '_about_box', None),
            FadeTooltip.active_instance(),
            getattr(tb, '_size_feedback', None),
            *list(getattr(tb, '_size_menus', ()) or ()),
            getattr(tb, 'shape_menu', None),
            getattr(self, 'help_window', None),
            getattr(self, 'color_palette', None),
            tb,
            getattr(self, 'overlay', None),
        ]
        prev_hwnd = HWND_TOPMOST
        for widget in layers_top_down:
            if widget is not None and widget.isVisible():
                hwnd = _set_topmost_noactivate(widget, insert_after=prev_hwnd)
                if hwnd:
                    prev_hwnd = hwnd

    def wakeup(self):
        """Called when a duplicate instance tries to launch. Show and raise the toolbar without stealing focus."""
        if not getattr(self.overlay, 'ink_visible', True):
            self.signals.toggle_visibility.emit()
        if self.overlay.isMinimized():
            self.overlay.showNormal()
        self.overlay.show()
        if self.toolbar.isMinimized():
            self.toolbar.showNormal()
        self.toolbar.show()
        self.enforce_z_order()
        if self.overlay._should_preserve_tablet_foreground():
            self.overlay._activate_for_tablet_profile()

    def hide_toolboxes(self):
        """Instantly close everything (used during canvas hide)."""
        self.signals.dismiss_transient_flyouts.emit()
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.cancel()
        if self.color_palette.isVisible() or self.color_palette._fade_state != 0:
            self.color_palette.instant_hide()
        if hasattr(self, 'help_window') and (self.help_window.isVisible() or self.help_window._fade_state != 0):
            self.help_window.instant_hide()
        if hasattr(self.toolbar, 'shape_menu'):
            self.toolbar.shape_menu.instant_hide()

    def _hide_popup_menus(self, hide_shape=True):
        """Close popup menus with fade, but NEVER the color palette."""
        tip = FadeTooltip.active_instance()
        if tip is not None:
            tip.cancel()
        if hide_shape and hasattr(self.toolbar, 'shape_menu') and self.toolbar.shape_menu.isVisible():
            self.toolbar.shape_menu.hide_menu()

    def _on_tool_switched(self, tool_name):
        """Handle tool switch: close competing popups (keep shape_menu when opening btn_shape) and sync swatch indicator."""
        self._hide_popup_menus(hide_shape=(tool_name != 'shape'))
        palette = getattr(self, 'color_palette', None)
        if palette is not None:
            if tool_name == 'highlighter':
                palette._sync_color_selection(self.overlay.highlighter_color.name())
            elif tool_name in ('pen', 'shape'):
                palette._sync_color_selection(self.overlay.pen_color.name())

    def _on_canvas_visibility_changed(self, visible):
        """Save sub-panel states when canvas is hidden. Restore is deferred."""
        if hasattr(self, 'tray') and self.tray:
            self.tray.sync_visibility(visible)
        if not visible:
            self.toolbar.hide_size_feedback()
            self._palette_was_visible = self._palette_was_visible or (self.color_palette._fade_state in (1, 2))
            self.hide_toolboxes()

    def _on_toolbar_expanded(self):
        """Called after toolbar fully expands. Now safe to fade in palette."""
        if self._palette_was_visible:
            self._palette_was_visible = False
            if getattr(self.color_palette, 'is_detached', False):
                self._clamp_to_screen(self.color_palette)
            else:
                self._dock_color_palette()
            self.color_palette.fade_in()

    def _dismiss_transient_flyouts(self):
        """Instantly dismiss open transient toolbar menus when dragging starts."""
        if hasattr(self.toolbar, 'shape_menu') and self.toolbar.shape_menu and self.toolbar.shape_menu.isVisible():
            self.toolbar.shape_menu.hide_menu()

    def _sync_toolboxes_position(self, delta):
        if self.color_palette.isVisible() and self.color_palette._fade_state in (1, 2):
            if not getattr(self.color_palette, 'is_detached', False) and not self.color_palette.has_been_dragged:
                pos = FloatingPanel._smart_position(self.color_palette, self.toolbar.btn_palette, prefer_left=True, gap=5)
                self.color_palette.move(pos)

    def toggle_color_palette(self):
        if self.color_palette._fade_state in (1, 2):
            self._palette_was_visible = False
            self.color_palette.fade_out()
            self.color_palette.is_detached = False
            self.color_palette.has_been_dragged = False
        else:
            self._dock_color_palette()
            self.color_palette.fade_in()

    def _dock_color_palette(self):
        """Reset the palette's temporary drag position and place it by the toolbar."""
        self.color_palette.is_detached = False
        self.color_palette.has_been_dragged = False
        # Docked mode: close toolbar flyouts & help window to prevent overlap.
        if hasattr(self, 'help_window') and self.help_window._fade_state in (1, 2):
            self.help_window.fade_out(120)
        if hasattr(self.toolbar, 'shape_menu') and self.toolbar.shape_menu and self.toolbar.shape_menu.isVisible():
            self.toolbar.shape_menu.hide_menu()
        pos = FloatingPanel._smart_position(
            self.color_palette,
            self.toolbar.btn_palette,
            prefer_left=True,
            gap=5,
        )
        self.color_palette.move(pos)
        self._clamp_to_screen(self.color_palette)

    def _clamp_to_screen(self, panel):
        """If a user-dragged panel has gone off-screen, clamp it to the screen with greatest overlap."""
        pg = panel.geometry()
        best_screen = None
        best_area = -1
        for scr in QApplication.screens():
            inter = pg.intersected(scr.geometry())
            area = max(0, inter.width()) * max(0, inter.height())
            if area > best_area:
                best_area = area
                best_screen = scr
        if panel is getattr(self, 'toolbar', None) and hasattr(panel, '_apply_viewport_density'):
            panel._apply_viewport_density(best_screen)
        avail = _safe_screen_rect(screen=best_screen, pos=pg.center(), available=True)
        max_x = max(avail.left() + 5, avail.right() - panel.width() - 5)
        max_y = max(avail.top() + 5, avail.bottom() - panel.height() - 5)
        x = max(avail.left() + 5, min(max_x, panel.x()))
        y = max(avail.top() + 5, min(max_y, panel.y()))
        if QPoint(x, y) != panel.pos():
            panel.move(x, y)
            return True
        return False

    def _quit_app(self):
        """Cleanly shut down the application, durably saving final state and releasing OS handles."""
        if getattr(self, '_quit_called', False):
            return
        self._quit_called = True
        if hasattr(self, '_settings_timer'):
            self._settings_timer.stop()
        self.toolbar.hide_size_feedback()
        pos = self.toolbar.pos()
        final_updates = dict(getattr(self, '_pending_settings', {}))
        self._pending_settings.clear()
        final_updates.update({
            'toolbar_x': pos.x(),
            'toolbar_y': pos.y(),
            'pen_size': self.overlay.pen_size,
            'highlighter_size': self.overlay.highlighter_size,
            'eraser_size': self.overlay.eraser_size,
            'scale_stroke_width': bool(self.overlay.scale_stroke_width),
            'stylus_button1_action': self.overlay._stylus_button1_action,
            'stylus_button2_action': self.overlay._stylus_button2_action,
        })
        if bool(self.settings.get('tablet_foreground_mode_explicit')):
            final_updates['tablet_foreground_mode'] = bool(self.overlay.tablet_foreground_mode)
        self.settings.set_many(final_updates, sync=True)
        if getattr(self.settings, '_last_write_error', None) and getattr(self, 'tray', None):
            _logger.warning("Final settings save error: %s", self.settings._last_write_error)
        if hasattr(self, 'hotkey_mgr') and self.hotkey_mgr:
            self.hotkey_mgr.unregister_all()
        if getattr(self, 'settings_dialog', None) is not None:
            self.settings_dialog.close()
        about_box = getattr(getattr(self, 'tray', None), '_about_box', None)
        if about_box is not None:
            about_box.close()
        if hasattr(self, 'help_window') and self.help_window:
            self.help_window.close()
        if hasattr(self, 'color_palette') and self.color_palette:
            self.color_palette.close()
        if hasattr(self, 'toolbar') and self.toolbar:
            self.toolbar.close()
        if hasattr(self, 'overlay') and self.overlay:
            self.overlay._closing = True
            self.overlay._explicit_hide = True
            self.overlay.close()
        FadeTooltip.shutdown()
        if hasattr(self, 'tray') and self.tray:
            self.tray.hide()
        if getattr(self, '_instance_guard', None) is not None:
            self._instance_guard.release()
            self._instance_guard = None
        QApplication.instance().quit()


def cleanup_app_exit(coordinator, guard=None, hotkey_mgr=None):
    """Best-effort interpreter-shutdown cleanup safe even after QApplication/QObject destruction."""
    hk = hotkey_mgr
    should_unreg = False
    try:
        if coordinator is not None and not getattr(coordinator, '_quit_called', False):
            should_unreg = True
            hk = getattr(coordinator, 'hotkey_mgr', None) or hk
    except Exception:
        should_unreg = (hk is not None)
    if should_unreg and hk is not None:
        try:
            hk.unregister_all()
        except Exception:
            pass
    if guard is not None:
        try:
            guard.release()
        except Exception:
            pass


# ── Entry point ──

if __name__ == '__main__':
    _install_crash_hook()
    app = QApplication(sys.argv)
    app.setAttribute(Qt.ApplicationAttribute.AA_CompressHighFrequencyEvents, False)
    main_icon = QIcon()
    for icon_name in ("app_icon.ico", "app_icon.png"):
        p = resource_path(icon_name)
        if os.path.exists(p):
            main_icon.addFile(p)
    if not main_icon.isNull():
        app.setWindowIcon(main_icon)
    app.setQuitOnLastWindowClosed(False)

    # Single instance guard — prevent duplicate processes
    guard = SingleInstanceGuard()
    if not guard.try_acquire():
        if guard.last_error in ('pipe_timeout', 'access_denied', 'listen_failed'):
            if guard.last_error == 'access_denied':
                detail = "An elevated (Administrator) instance of Pen 11 is already running."
            elif guard.last_error == 'listen_failed':
                detail = "Pen 11 could not initialize its local instance pipe. Try closing conflicting instances or restarting."
            else:
                detail = "Pen 11 appears to be running already but did not respond to wake up. Check Task Manager if needed."
            _logger.warning("SingleInstanceGuard blocked launch (%s): %s", guard.last_error, detail)
            _user32.MessageBoxW(None, detail, "Pen 11", 0x00000030)
        sys.exit(0)

    coordinator = MainAppCoordinator()
    coordinator._instance_guard = guard
    guard.wakeup.connect(coordinator.wakeup)
    app.aboutToQuit.connect(coordinator._quit_app)

    atexit.register(cleanup_app_exit, coordinator, guard, getattr(coordinator, 'hotkey_mgr', None))
    sys.exit(app.exec())
