# Pen 11 User Guide

> **Version:** v2.4.0 (`2027-01-02`)  
> **For:** Windows 10 and Windows 11

---

## Table of Contents

1. [What Pen 11 Does](#1-what-pen-11-does)
2. [Get Started](#2-get-started)
3. [Toolbar Buttons](#3-toolbar-buttons)
4. [Everyday Tasks](#4-everyday-tasks)
5. [Using a Drawing Tablet](#5-using-a-drawing-tablet)
6. [Keyboard Shortcuts](#6-keyboard-shortcuts)
7. [Settings](#7-settings)
8. [Troubleshooting](#8-troubleshooting)
9. [Reset or Uninstall](#9-reset-or-uninstall)

---

## 1. What Pen 11 Does

**Pen 11** lets you draw, highlight, add shapes, and edit your marks on top of Windows apps such as slides, browsers, PDFs, and video calls.

- **Choose how to use it:** Open the portable app, or install it just for your Windows account.
- **Keep working underneath:** Use Cursor Mode to click buttons and links below your drawings.
- **Your choices are remembered:** Pen 11 saves your preferred colors, tool sizes, toolbar position, and shortcuts.

---

## 2. Get Started

1. **Open Pen 11:** Double-click the portable app, or open the installed app from the Start Menu.
2. **Draw:** The Pen is ready. Drag with your mouse or stylus.
3. **Click the app underneath:** Press **`Ctrl+Shift+2`**. Your drawings stay visible while clicks go to the app below.
4. **Hide or show drawings:** Press **`Ctrl+Shift+1`**.
5. **Close Pen 11:** Press **`Ctrl+Q`**, or choose **Exit** from the Pen 11 tray icon menu near the clock.

---

## 3. Toolbar Buttons

You can reposition the toolbar by dragging the **grip handle at the top** or any empty space on it. Its position is saved automatically.

| Control | What It Does |
| :--- | :--- |
| **Grip handle** | Drag to move the toolbar. |
| **Canvas toggle** | Hide or show your drawings. |
| **Cursor Mode** | Click the app underneath while keeping your drawings visible. |
| **Select** | Choose drawings to move, resize, recolor, or delete them. |
| **Pen / Highlighter / Eraser** | Draw, mark, or remove strokes. Hold a tool button to choose its size. |
| **Shapes** | Draw lines, arrows, rectangles, circles, or triangles. |
| **Color palette** | Choose a drawing color. |
| **Background** | Switch between a clear screen, whiteboard, and blackboard. |
| **Clear** | Remove drawings. Press `Ctrl+Z` to undo. |
| **`i` Help button** | Open the in-app shortcut and help list. |

---

## 4. Everyday Tasks

### Draw, Highlight, and Erase
- Choose **Pen** (`Ctrl+1`), **Highlighter** (`Ctrl+2`), or **Eraser** (`Ctrl+3`), then drag on the screen.
- Hold a tool button to choose a different size.

### Choose a Color
- Click the **Color palette** button or press **`Ctrl+P`**, then choose a color.
- Select drawings first if you want to recolor marks you have already made.

### Draw Clean Shapes
1. Click the **Shapes** button and select **Line**, **Arrow**, **Rectangle**, **Rounded Rectangle**, **Circle**, or **Triangle**.
2. Drag across the screen to draw it.
3. Hold **`Shift`** while dragging to make a straight line or an evenly sized shape.

### Use Whiteboard or Blackboard Mode
- Press **`Ctrl+B`** or click the background button to switch between the clear screen, whiteboard, and blackboard.
- Use the clear screen to see the app underneath again.

### Move, Resize, Rotate, and Delete Existing Drawings
1. Switch to **Select** (`Ctrl+Alt+S` or click `↖️`).
2. **Click** a stroke (or **drag a lasso loop** around several strokes) to select them.
3. Drag the selection to move it. Use its handles to resize or rotate it.
4. Choose a color to recolor the selection, or press **`Delete`** to remove it.
5. Press **`Esc`** to cancel or deselect.

### Undo and Redo History
- **Undo:** `Ctrl+Z`.
- **Redo:** `Ctrl+Y` or `Ctrl+Shift+Z`.
- You can undo a clear-screen action with **`Ctrl+Z`**.

---

## 5. Using a Drawing Tablet

- Pen 11 works with a mouse or stylus. With a pressure-sensitive tablet, pressing harder makes thicker lines.
- On supported styluses, flipping to the eraser end switches to the Eraser.
- The side buttons are set to **hold to erase** and **undo** by default. Change these actions in **Tray → Settings & Shortcuts...**.
- If your tablet driver uses app-specific settings, you can turn **Tablet Profile Mode** on or off from Settings.

---

## 6. Keyboard Shortcuts

| Shortcut | What it does |
| :--- | :--- |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | Choose Pen / Highlighter / Eraser |
| `Ctrl+Alt+S` | Select and edit drawings |
| `Ctrl+Shift+1` | Hide or show drawings |
| `Ctrl+Shift+2` | Click through to the app underneath |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo |
| `Ctrl+Shift+C` | Clear drawings (undo with `Ctrl+Z`) |
| `Ctrl+B` | Switch between clear screen, whiteboard, and blackboard |
| `Ctrl+P` | Open or close the color palette |
| `Ctrl+Q` | Exit Pen 11 |

You can change shortcuts and tablet-button actions in **Tray → Settings & Shortcuts...**. The **`i` Help button** in the toolbar shows the complete list.

---

## 7. Settings

Right-click the **Pen 11 icon near the clock** to open the tray menu. Choose **Settings & Shortcuts...** to:

- Change keyboard shortcuts if they conflict with another app.
- Choose what your tablet's side buttons do.
- Turn Tablet Profile Mode on or off.
- Adjust how drawings behave when you resize them.

Changes are saved automatically. Use **Reset Defaults** in Settings if you want to restore the original shortcuts.

---

## 8. Troubleshooting

### A shortcut does not work
Another app may already use that key combination. Open **Tray → Settings & Shortcuts...** and choose a different shortcut.

### Pen 11 does not draw over an app
Windows may prevent Pen 11 from drawing over apps running as Administrator. Try drawing over a regular app instead.

### Pen 11 seems to interfere with another app's shortcuts
Open **Tray → Settings & Shortcuts...** and change the conflicting shortcuts. You can also pause shortcuts for selected apps in Settings.

### The toolbar or drawings disappeared
Check the Pen 11 icon near the clock, or press **`Ctrl+Shift+1`** to show your drawings again.

### Pen 11 is already running
Look for its icon near the clock. If it is not responding, close Pen 11 from Task Manager and open it again.

### Where can I find an error log?
If Support asks for it, the log is saved here:
```text
%LOCALAPPDATA%\Pen11\pen11.log
```

---

## 9. Reset or Uninstall

Pen 11 saves settings and its error log in your Windows user folders.

| Purpose | Path |
| :--- | :--- |
| **Saved settings & custom shortcuts** | `%APPDATA%\Pen11\settings.json` |
| **Diagnostic & error log** | `%LOCALAPPDATA%\Pen11\pen11.log` (rotates automatically at 256 KB, up to 2 backups) |

- **Reset settings:** Close Pen 11 and delete `%APPDATA%\Pen11\settings.json`. Your settings return to their defaults the next time you open the app.
- **Uninstall the installed copy:** Use **Windows Settings → Apps → Installed apps**. Your settings and logs are kept. Delete the folders above separately if you want to remove them too.
- **Remove the portable copy:** Close Pen 11 and delete `Pen 11.exe`. Settings and logs are kept unless you remove their folders above.
