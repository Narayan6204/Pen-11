import os
import sys
import unittest

if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QApplication

import main
from storage import DEFAULTS, SettingsManager


class MockSignal:
    def connect(self, *_args, **_kwargs):
        pass

    def emit(self, *_args, **_kwargs):
        pass


class MockSignals:
    def __getattr__(self, _name):
        return MockSignal()


app = QApplication.instance() or QApplication(sys.argv)


def make_stroke(x, y, width=40, height=40, color="#000000"):
    path = QPainterPath()
    path.addRect(QRectF(x, y, width, height))
    return {
        "path": path,
        "pen": QPen(QColor(color), 4),
        "mode": main.ToolMode.PEN,
    }


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.window = main.OverlayWindow(MockSignals())
        self.window.paths = [
            make_stroke(100, 100),
            make_stroke(220, 100),
        ]
        self.window.mode = main.ToolMode.SELECT

    def tearDown(self):
        self.window.close()

    def test_lasso_requires_visible_stroke_containment(self):
        inside = QPainterPath()
        inside.addRect(QRectF(90, 90, 60, 60))
        crossing = QPainterPath()
        crossing.addRect(QRectF(90, 90, 35, 60))

        self.assertTrue(self.window._path_fully_contained(inside, self.window.paths[0]))
        self.assertFalse(self.window._path_fully_contained(crossing, self.window.paths[0]))

    def test_recolor_is_undoable(self):
        self.window.selected_path_indices = [0]
        before = QColor(self.window.paths[0]["pen"].color())

        self.window.set_color("#ff0000")
        self.assertEqual(self.window.paths[0]["pen"].color(), QColor("#ff0000"))
        self.assertEqual(self.window.undo_history[-1]["type"], "recolor")

        self.window.undo()
        self.assertEqual(self.window.paths[0]["pen"].color(), before)

    def test_transform_is_one_undoable_gesture(self):
        self.window.selected_path_indices = [0]
        before = list(self.window._capture_selection_states([0]))
        self.window.selection_start_states = list(before)
        self.window.paths[0]["path"] = self.window.paths[0]["path"].translated(25, 10)
        self.window.paths[0]["obb"] = self.window.paths[0]["path"].boundingRect()

        self.window._record_selection_transform()
        self.assertEqual(self.window.undo_history[-1]["type"], "transform")

        self.window.undo()
        self.assertEqual(
            self.window.paths[0]["path"].boundingRect(),
            before[0]["path"].boundingRect(),
        )

    def test_corner_scale_uses_opposite_anchor(self):
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()
        self.window._begin_selection_scale(
            type("Event", (), {
                "position": lambda _self: QPointF(100, 100),
                "accept": lambda _self: None,
            })(),
            0,
        )
        self.assertEqual(self.window.selection_scale_handle, 0)
        self.assertEqual(self.window.selection_action, "scale")

    def test_mouse_pause_does_not_start_mid_stroke_shape_detection(self):
        self.window.mode = main.ToolMode.PEN
        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            QPointF(20, 20),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QMouseEvent.Type.MouseMove,
            QPointF(40, 40),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        self.window.mousePressEvent(press)
        self.window.mouseMoveEvent(move)

        self.assertTrue(self.window.drawing)
        self.assertGreaterEqual(len(self.window.raw_points), 2)

        release = QMouseEvent(
            QMouseEvent.Type.MouseButtonRelease,
            QPointF(60, 60),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        self.window.mouseReleaseEvent(release)

    def test_cursor_toggle_preserves_drawings_and_restores_mode(self):
        self.window.mode = main.ToolMode.HIGHLIGHTER
        paths_before = list(self.window.paths)

        self.window.toggle_cursor_mode()

        self.assertEqual(self.window.mode, main.ToolMode.CURSOR)
        self.assertTrue(self.window.is_click_through)
        self.assertEqual(self.window.paths, paths_before)

        self.window.toggle_cursor_mode()

        self.assertEqual(self.window.mode, main.ToolMode.HIGHLIGHTER)
        self.assertFalse(self.window.is_click_through)

    def test_visibility_toggle_does_not_leave_cursor_mode(self):
        self.window.toggle_cursor_mode()

        self.window.toggle_visibility()
        self.assertFalse(self.window.ink_visible)
        self.window.toggle_visibility()

        self.assertTrue(self.window.ink_visible)
        self.assertEqual(self.window.mode, main.ToolMode.CURSOR)
        self.assertTrue(self.window.is_click_through)


class SelectionResizeTests(unittest.TestCase):
    def setUp(self):
        self.signals = main.ShortcutSignals()
        self.window = main.OverlayWindow(self.signals)
        self.window.resize(1920, 1080)
        self.window.mode = main.ToolMode.SELECT

    def tearDown(self):
        self.window.close()

    @staticmethod
    def _mouse_ev(ev_type, pos, modifiers=Qt.KeyboardModifier.NoModifier):
        buttons = Qt.MouseButton.NoButton if ev_type == QMouseEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        return QMouseEvent(ev_type, QPointF(pos), Qt.MouseButton.LeftButton, buttons, modifiers)

    def _drag_handle(self, handle_idx, start_pos, target_pos, modifiers=Qt.KeyboardModifier.NoModifier, release=True):
        self.window._begin_selection_scale(self._mouse_ev(QMouseEvent.Type.MouseButtonPress, start_pos, modifiers), handle_idx)
        self.window.selection_resize_pending = False
        self.window.mouseMoveEvent(self._mouse_ev(QMouseEvent.Type.MouseMove, target_pos, modifiers))
        if release:
            self.window.mouseReleaseEvent(self._mouse_ev(QMouseEvent.Type.MouseButtonRelease, target_pos, modifiers))

    def test_repeated_shrink_clamped_and_stroke_remains_visible(self):
        pts = [QPointF(100 + i * 25.0, 200 + (i % 2) * 20.0) for i in range(5)]
        pressures = [0.2, 0.9, 0.4, 1.0, 0.6]
        path = QPainterPath(pts[0])
        for p in pts[1:]:
            path.lineTo(p)
        stroke = {
            "path": path,
            "obb": QPolygonF(path.boundingRect()),
            "pen": QPen(QColor("#FF0000"), 6.0),
            "mode": main.ToolMode.PEN,
            "points": pts,
            "pressures": pressures,
        }
        self.window.paths = [stroke]
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()

        # Attempt 5 aggressive corner-2 shrinks past the TL anchor
        for _ in range(5):
            tl = self.window.master_obb.at(0)
            br = self.window.master_obb.at(2)
            self._drag_handle(2, br, QPointF(tl.x() - 200, tl.y() - 200), Qt.KeyboardModifier.ShiftModifier)

        rect = self.window.paths[0]["path"].boundingRect()
        self.assertGreaterEqual(max(rect.width(), rect.height()), 11.9)
        self.assertGreaterEqual(min(rect.width(), rect.height()), 3.9)

        # Variable-pressure _draw_quad must still render visible ink
        img = QImage(300, 300, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        s = self.window.paths[0]
        self.window._draw_stroke(painter, s["path"], s["pen"], s["mode"], s.get("points"), s.get("pressures"))
        painter.end()
        alpha_sum = sum(img.pixelColor(x, y).alpha() for x in range(300) for y in range(300))
        self.assertGreater(alpha_sum, 0)

        # Free non-uniform shrink keeps major >= 12px and minor >= 4px
        self._drag_handle(2, self.window.master_obb.at(2), QPointF(tl.x(), tl.y()))
        rect2 = self.window.paths[0]["path"].boundingRect()
        self.assertGreaterEqual(max(rect2.width(), rect2.height()), 11.9)
        self.assertGreaterEqual(min(rect2.width(), rect2.height()), 3.9)

    def test_repeated_enlarge_clamped_and_spatial_grid_safe(self):
        stroke = make_stroke(100, 100, width=100, height=100)
        stroke["obb"] = QPolygonF(stroke["path"].boundingRect())
        self.window.paths = [stroke]
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()

        for _ in range(3):
            br = self.window.master_obb.at(2)
            self._drag_handle(2, br, QPointF(br.x() + 50000, br.y() + 50000), Qt.KeyboardModifier.ShiftModifier)

        rect = self.window.paths[0]["path"].boundingRect()
        max_dim_px = 3840.0  # 1920 * 2.0
        self.assertLessEqual(rect.width(), max_dim_px + 1.0)
        self.assertLessEqual(rect.height(), max_dim_px + 1.0)

        self.window._rebuild_spatial_grid()
        self.assertLessEqual(len(self.window._spatial_cells), 16384)
        self.window._spatial_add_index(0, QRectF(-1e9, -1e9, 2e9, 2e9))
        self.window._spatial_add_index(0, QRectF(float("nan"), 0.0, 10.0, 10.0))

    def test_scale_stroke_width_fixed_proportional_and_alt_toggle_no_ratchet(self):
        stroke = make_stroke(100, 100, width=100, height=100)
        stroke["obb"] = QPolygonF(stroke["path"].boundingRect())
        stroke["pen"].setWidthF(8.0)
        self.window.paths = [stroke]
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()

        # Fixed mode (default): shrink 0.5x keeps 8.0
        self.assertFalse(self.window.scale_stroke_width)
        tl = self.window.master_obb.at(0)
        br = self.window.master_obb.at(2)
        self._drag_handle(2, br, tl + (br - tl) * 0.5, Qt.KeyboardModifier.ShiftModifier)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)
        self.assertNotIn("unclamped_width", self.window.paths[0])

        # Mid-drag Alt toggle on then off restores exact width without stale state
        tl = self.window.master_obb.at(0)
        br = self.window.master_obb.at(2)
        target_2x = tl + (br - tl) * 2.0
        self._drag_handle(2, br, target_2x, Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier, release=False)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 16.0, places=2)
        self.window.mouseMoveEvent(self._mouse_ev(QMouseEvent.Type.MouseMove, target_2x, Qt.KeyboardModifier.ShiftModifier))
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)
        self.assertNotIn("unclamped_width", self.window.paths[0])
        self.window.mouseReleaseEvent(self._mouse_ev(QMouseEvent.Type.MouseButtonRelease, target_2x))

        # Proportional via Alt: shrink 0.1x (unclamped=0.8, rendered=1.0), then grow 10x -> recovers 8.0 (zero ratchet!)
        self.window.paths = [make_stroke(100, 100, width=400, height=400)]
        self.window.paths[0]["obb"] = QPolygonF(self.window.paths[0]["path"].boundingRect())
        self.window.paths[0]["pen"].setWidthF(8.0)
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()

        tl = self.window.master_obb.at(0)
        br = self.window.master_obb.at(2)
        self._drag_handle(2, br, tl + (br - tl) * 0.1, Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)
        self.assertAlmostEqual(self.window.paths[0]["unclamped_width"], 0.8, places=2)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 1.0, places=2)

        tl = self.window.master_obb.at(0)
        br = self.window.master_obb.at(2)
        self._drag_handle(2, br, tl + (br - tl) * 10.0, Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)
        self.assertAlmostEqual(self.window.paths[0]["unclamped_width"], 8.0, places=2)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)

        # Undo + redo restore exact clamped & unclamped widths
        self.window.undo()
        self.assertAlmostEqual(self.window.paths[0]["unclamped_width"], 0.8, places=2)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 1.0, places=2)
        self.window.redo()
        self.assertAlmostEqual(self.window.paths[0]["unclamped_width"], 8.0, places=2)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)

        # Setting enabled + Alt mid-drag inverts back to Fixed width; cancel restores pre-drag width
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()
        self.signals.toggle_scale_stroke_width.emit(True)
        self.assertTrue(self.window.scale_stroke_width)
        tl = self.window.master_obb.at(0)
        br = self.window.master_obb.at(2)
        self._drag_handle(2, br, tl + (br - tl) * 1.25, Qt.KeyboardModifier.ShiftModifier, release=False)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 10.0, places=2)
        self.window._cancel_selection_interaction()
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)
        self._drag_handle(2, br, tl + (br - tl) * 2.0, Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier)
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 8.0, places=2)

        # 1D horizontal line: dragging vertical handle without Shift ignores phantom 28px padding width scaling
        hpath = QPainterPath(QPointF(100, 200))
        hpath.lineTo(QPointF(300, 200))
        hline = {"path": hpath, "obb": QPolygonF(hpath.boundingRect()), "pen": QPen(QColor("#000000"), 5.0), "mode": main.ToolMode.PEN}
        self.window.paths = [hline]
        self.window.selected_path_indices = [0]
        self.window._recalculate_master_obb()
        self._drag_handle(4, QPointF(200, 186), QPointF(200, 130))
        self.assertAlmostEqual(self.window.paths[0]["pen"].widthF(), 5.0, places=2)

    def test_settings_scale_stroke_width_sanitize_and_tray_sync(self):
        self.assertFalse(DEFAULTS["scale_stroke_width"])
        self.assertTrue(SettingsManager._sanitize("scale_stroke_width", True))
        self.assertFalse(SettingsManager._sanitize("scale_stroke_width", False))
        self.assertFalse(SettingsManager._sanitize("scale_stroke_width", "yes"))
        self.assertFalse(SettingsManager._sanitize("scale_stroke_width", 1))

        tray = main.AppSystemTray(self.signals)
        tray.sync_scale_stroke_width(True)
        self.assertTrue(tray.action_scale_stroke_width.isChecked())
        tray.sync_scale_stroke_width(False)
        self.assertFalse(tray.action_scale_stroke_width.isChecked())


if __name__ == "__main__":
    unittest.main()
