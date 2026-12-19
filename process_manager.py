"""
Pen 11 — Single Instance Guard
Prevents multiple instances of the app from running simultaneously.
Uses a Win32 named mutex for race-free lock acquisition and QLocalServer/QLocalSocket
to send WAKEUP to the primary instance when a second instance launches.
"""
import ctypes
from ctypes import wintypes
import os
import sys
import time
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5

if sys.platform == 'win32':
    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
    _sess = wintypes.DWORD(0)
    _SESSION_ID = _sess.value if _kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(_sess)) else 0
else:
    _kernel32 = None
    _SESSION_ID = 0

PIPE_NAME = f'Pen11_SingleInstance_v1_s{_SESSION_ID}'
MUTEX_NAME = 'Local\\Pen11_SingleInstance_Mutex_v1'


class SingleInstanceGuard(QObject):
    """
    Call try_acquire() at startup.
    - Returns True if this is the primary (first) instance.
    - Returns False if another instance is already running (sends WAKEUP and should exit).

    Connect to the `wakeup` signal to be notified when a duplicate instance tries to launch.
    """
    wakeup = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = None
        self._mutex = None
        self.last_error = None

    def try_acquire(self) -> bool:
        """
        Attempt to become the primary instance.
        Returns True if successful, False if another instance already owns the lock.
        """
        self.last_error = None
        already_running = False
        access_denied = False
        if _kernel32 is not None:
            handle = _kernel32.CreateMutexW(None, False, MUTEX_NAME)
            err = ctypes.get_last_error()
            if handle:
                if err == ERROR_ALREADY_EXISTS:
                    _kernel32.CloseHandle(handle)
                    already_running = True
                else:
                    self._mutex = handle
            elif err in (ERROR_ACCESS_DENIED, ERROR_ALREADY_EXISTS):
                # Another integrity level (e.g. elevated instance) already owns this mutex
                already_running = True
                access_denied = (err == ERROR_ACCESS_DENIED)

        # Only probe/yield over IPC when another instance already owns the OS mutex;
        # holding our newly acquired mutex prevents an exiting primary's closing pipe from killing us.
        if already_running:
            socket = QLocalSocket()
            sent = False
            try:
                deadline = time.monotonic() + 1.5
                while True:
                    socket.abort()
                    socket.connectToServer(PIPE_NAME)
                    remaining_ms = max(50, int((deadline - time.monotonic()) * 1000))
                    if socket.waitForConnected(remaining_ms):
                        socket.write(b'WAKEUP')
                        socket.flush()
                        socket.waitForBytesWritten(1000)
                        socket.disconnectFromServer()
                        sent = True
                        self.last_error = 'already_running'
                        self.release()
                        return False
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
            finally:
                if not sent:
                    socket.abort()
                socket.deleteLater()

            self.last_error = 'access_denied' if access_denied else 'pipe_timeout'
            return False

        # No existing server — we are the primary instance
        QLocalServer.removeServer(PIPE_NAME)

        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_new_connection)
        if not self._server.listen(PIPE_NAME):
            # Pipe failure after acquiring mutex: if another server appeared, yield cleanly
            if self._server.serverError():
                self.last_error = 'listen_failed'
                self._server.close()
                self._server = None
                self.release()
                return False
        return True

    def release(self):
        """Release the server and OS mutex cleanly."""
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._mutex and _kernel32 is not None:
            _kernel32.CloseHandle(self._mutex)
            self._mutex = None

    def _on_new_connection(self):
        """Dispatch incoming IPC connections into isolated per-socket handlers."""
        while self._server and self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            if conn is not None:
                self._attach_connection(conn)

    def _attach_connection(self, conn):
        """Attach non-blocking readyRead + disconnect + timeout handlers in isolated scope."""
        buf = bytearray()
        done = False
        timer = QTimer(conn)
        timer.setSingleShot(True)
        timer.setInterval(500)

        def _finish():
            nonlocal done
            if done:
                return
            done = True
            timer.stop()
            try:
                conn.close()
            except Exception:
                pass
            conn.deleteLater()

        def _drain():
            if done:
                return
            buf.extend(bytes(conn.readAll()))
            text = buf.decode('utf-8', errors='ignore')
            if 'WAKEUP' in text or len(buf) >= 64:
                _finish()
                if 'WAKEUP' in text:
                    self.wakeup.emit()

        def _on_disconnect():
            _drain()
            _finish()

        timer.timeout.connect(_finish)
        conn.readyRead.connect(_drain)
        conn.disconnected.connect(_on_disconnect)
        _drain()
        if not done:
            if conn.state() == QLocalSocket.LocalSocketState.ConnectedState or conn.bytesAvailable() > 0:
                timer.start()
            else:
                _finish()
