# Pen 11

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-lightgrey.svg)
[![Release](https://img.shields.io/badge/release-v2.4.0-blue.svg)](https://github.com/Narayan6204/Pen-11/releases/latest)
[![Website](https://img.shields.io/badge/Website-pen--11.pages.dev-orange?style=flat&logo=cloudflarepages)](https://pen-11.pages.dev/)

Pen 11 is a free Windows app for drawing, highlighting, and adding shapes on top of anything on your screen. Use it with a mouse or drawing tablet, then keep working in the app underneath.

**Latest release: v2.4.0** — includes easier tablet setup, customizable stylus buttons, an optional installer, and reliability fixes.

🌐 [Official website and downloads](https://pen-11.pages.dev/) · 📘 [Simple user guide](docs/USER_GUIDE.md) · 🧭 [Developer reference](docs/PEN11_NOTION_GUIDE.md)

<p align="center">
  <img src="assets/screenshot_palette.png" alt="Pen 11 Toolbar & Color Palette" height="400" style="margin: 0 28px;">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/screenshot_shapes.png" alt="Pen 11 Shapes Menu" height="400" style="margin: 0 28px;">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/screenshot_cursor.png" alt="Pen 11 Cursor Flyout" height="400" style="margin: 0 28px;">
</p>

---

## What Pen 11 Can Do

- Draw, highlight, erase, and add arrows, lines, circles, and other shapes over your screen.
- Use a mouse or a pressure-sensitive drawing tablet.
- Select drawings to move, resize, rotate, recolor, or delete them.
- Use keyboard shortcuts to switch tools, hide the drawing layer, or click through to the app underneath.
- Choose the portable app or the optional installer. The installer is only for your Windows account and does not need administrator permission.
- Keep your settings between launches; uninstalling the installed copy keeps your settings and logs.

---

## Who It's For

* **🎓 Educators & Teachers:**
  Mark up slides, worksheets, PDFs, and lessons while teaching.
* **💻 Developers & Designers:**
  Point out code, draw quick diagrams, and discuss designs without leaving the app you're showing.
* **🎤 Business Presenters & Streamers:**
  Highlight important details during a presentation, meeting, or screen recording.

---

## ⚡ 3-Step Quick Start Guide

Get started in three steps:

1. **Download:** Choose the portable app or the optional Windows installer from the [latest release](https://github.com/Narayan6204/Pen-11/releases/latest).
2. **Draw:** Use your mouse or tablet. Press `Ctrl+1` for Pen, `Ctrl+2` for Highlighter, and `Ctrl+3` for Eraser.
3. **Keep working:** Press `Ctrl+Shift+2` to click through to the app underneath. Press `Ctrl+Shift+1` to hide or show your drawings.

Use `Ctrl+Z` to undo and `Ctrl+Y` to redo. See the [user guide](docs/USER_GUIDE.md) for more help.

---

## 📦 Release v2.4.0 (2027-01-02)

See the [plain-language v2.4.0 release notes](docs/releases/v2.4.0.md) and download the portable app, ZIP, or optional Windows installer from the [GitHub release page](https://github.com/Narayan6204/Pen-11/releases/tag/v2.4.0).

The per-user installer does not require administrator permission or add Pen 11 to Windows startup. It creates a Start Menu shortcut, offers an optional desktop shortcut, and preserves your settings and logs if you uninstall it.

Most people can skip the file checks below. If you want to verify a download, compare its size and SHA-256 value with the downloaded file.

| Release download | Size | SHA-256 |
| :--- | :--- | :--- |
| `Pen.11.exe` / `Pen11-x64.exe` | `26,510,357` bytes (`25.3 MB`) | `989D7E3E9BE10F2A06C1F69F8BAD84D8773D68B844D45367AC961087B82A54F0` |
| `Pen-11-v2.4.0-Windows.zip` | `26,241,489` bytes (`25.0 MB`) | `723FB9737E971353AF468E8DF9A588404B9FEF23F9F60F0FEDB4E6485F41534F` |
| `Pen-11-Setup-2.4.0.0.exe` | `28,279,939` bytes (`27.0 MB`) | `1BCCB2193753FE138C2132994F92C1B50DD51662CF718BE09C20D7A1F0D4DB9A` |

---

Previous versions remain available in the [GitHub release archive](https://github.com/Narayan6204/Pen-11/releases).

---

## Common Shortcuts

| Shortcut | What it does |
| :--- | :--- |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+3` | Choose Pen / Highlighter / Eraser |
| `Ctrl+Alt+S` | Select and edit drawings |
| `Ctrl+Shift+1` | Hide or show drawings |
| `Ctrl+Shift+2` | Click through to the app underneath |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo |
| `Ctrl+Shift+C` | Clear drawings (you can undo this) |
| `Ctrl+B` | Switch between clear screen, whiteboard, and blackboard |

Shortcuts can be changed in **Tray → Settings & Shortcuts...**. The toolbar's **`i` Help** button and the [user guide](docs/USER_GUIDE.md) have the complete list.

---

## Helpful Answers

### Do I have to install it?
No. The portable app runs without installation. The optional installer adds a Start Menu shortcut, needs no administrator permission, and does not start Pen 11 when Windows starts.

### Will my settings stay if I uninstall?
Yes. The installer removes Pen 11 and its shortcuts, but keeps your settings and logs. You can remove those separately if you want a full reset; the [user guide](docs/USER_GUIDE.md) explains how.

### Does it work with a drawing tablet?
Yes. Pen 11 supports mouse and stylus drawing. It can automatically enable the tablet profile mode for supported Gaomon, Wacom, and Huion drivers; you can turn that mode off in Settings.

### Can I click the app underneath my drawings?
Yes. Press `Ctrl+Shift+2` to turn on Cursor Mode. Your drawings stay visible while clicks go to the app below.

---

## 💻 System Requirements

* Windows 10 or Windows 11, 64-bit
* A mouse or compatible drawing tablet
* The latest download sizes and file checksums are listed on the [GitHub release page](https://github.com/Narayan6204/Pen-11/releases/latest).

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

## 📄 License & Credits

Released under the **[MIT License](LICENSE)** (Copyright © 2026 Narayan Dev).

Developed with ♥ by **Narayan Dev**.
