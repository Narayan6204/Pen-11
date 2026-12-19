/**
 * shortcuts.js
 * Pen 11 Keyboard Shortcuts Data & Interactive Search / Category Filter Matrix.
 */

export const SHORTCUTS_DATA = [
  {
    category: 'Drawing Tools',
    action: 'Select Pen Tool',
    keys: ['Ctrl', '1'],
    description: 'Activates the smooth, pressure-sensitive vector pen nib. Remappable; global by default or scoped in Safe Mode via Tray → Settings & Shortcuts.'
  },
  {
    category: 'Drawing Tools',
    action: 'Select Highlighter Tool',
    keys: ['Ctrl', '2'],
    description: 'Switches to the translucent marker nib. Remappable; global by default or scoped in Safe Mode and per-app exclusions.'
  },
  {
    category: 'Drawing Tools',
    action: 'Select Eraser Tool',
    keys: ['Ctrl', '3'],
    description: 'Erases strokes and shapes via 128×128 spatial hash hit-testing. Remappable; yields to active apps in Safe Mode.'
  },
  {
    category: 'Drawing Tools',
    action: 'Constrain Shapes & Angles',
    keys: ['Shift', 'Drag'],
    description: 'Snaps Line/Arrow angles to 45°, Rectangle/Circle to 1:1 aspect ratio, and Triangle to a 90° right angle.'
  },
  {
    category: 'Selection & Smart Objects',
    action: 'Selection Mode',
    keys: ['Ctrl', 'Alt', 'S'],
    description: 'Always global (remappable). Activates lasso selection with zero-flicker Oriented Bounding Box (OBB) move, rotate, scale, recolor, and delete controls.'
  },
  {
    category: 'Selection & Smart Objects',
    action: 'Scale Stroke Width on Resize',
    keys: ['Alt', 'Resize'],
    description: 'Temporarily toggles proportional stroke-width scaling while resizing a selection (persistent toggle in Tray & Settings).'
  },
  {
    category: 'Selection & Smart Objects',
    action: 'Delete Selected Objects',
    keys: ['Delete', 'Backspace'],
    separator: ' / ',
    description: 'Removes all currently selected strokes and shapes in Selection Mode.'
  },
  {
    category: 'Selection & Smart Objects',
    action: 'Cancel Selection / Clear Selection',
    keys: ['Esc'],
    description: 'Cancels an active lasso or transform (drag, rotate, scale) and clears selected strokes in Selection Mode.'
  },
  {
    category: 'Canvas Controls',
    action: 'Hide / Show Canvas',
    keys: ['Ctrl', 'Shift', '1'],
    description: 'Always global (remappable). Collapses the toolbar into a floating pill and hides or shows ink without clearing it.'
  },
  {
    category: 'Canvas Controls',
    action: 'Toggle Cursor Mode',
    keys: ['Ctrl', 'Shift', '2'],
    description: 'Toggles click-through Cursor Mode so you can interact with underlying apps. Disabled while the canvas is hidden.'
  },
  {
    category: 'Canvas Controls',
    action: 'Undo Last Action',
    keys: ['Ctrl', 'Z'],
    description: 'Steps backward in the 5,000-entry undo history (scoped while drawing; toolbar Undo button removed in favor of Ctrl+Z).'
  },
  {
    category: 'Canvas Controls',
    action: 'Redo Action',
    keys: ['Ctrl', 'Y', 'Ctrl', 'Shift', 'Z'],
    chords: [['Ctrl', 'Y'], ['Ctrl', 'Shift', 'Z']],
    separator: ' / ',
    description: 'Steps forward through undone strokes, clears, recolors, and transforms (scoped while drawing; both bindings remappable).'
  },
  {
    category: 'Canvas Controls',
    action: 'Clear Screen',
    keys: ['Ctrl', 'Shift', 'C'],
    description: 'Clears all strokes from the screen (undoable via Ctrl+Z, up to 10 clear snapshots stored; scoped while drawing).'
  },
  {
    category: 'Styling & Sizing',
    action: 'Toggle Color Palette',
    keys: ['Ctrl', 'P'],
    description: 'Opens or closes the floating 12-color curated swatch panel (scoped while drawing).'
  },
  {
    category: 'Canvas Controls',
    action: 'Cycle Background Mode',
    keys: ['Ctrl', 'B'],
    description: 'Cycles smoothly between Transparent Desktop, Whiteboard, and Blackboard modes (scoped while drawing).'
  },
  {
    category: 'Styling & Sizing',
    action: 'Increase Nib Size',
    keys: ['Ctrl', ']'],
    description: '+1px Pen/Shape • +5px Highlighter • +10px Eraser (hold to repeat; scoped while drawing).'
  },
  {
    category: 'Styling & Sizing',
    action: 'Decrease Nib Size',
    keys: ['Ctrl', '['],
    description: '-1px Pen/Shape • -5px Highlighter • -10px Eraser (hold to repeat; scoped while drawing).'
  },
  {
    category: 'Styling & Sizing',
    action: 'Resize Active Nib Continuously',
    keys: ['Shift', 'Mouse Wheel'],
    description: 'Scrolls active nib thickness continuously while drawing (+1px Pen/Shape • +5px Highlighter • +10px Eraser).'
  },
  {
    category: 'Canvas Controls',
    action: 'Exit Pen 11',
    keys: ['Ctrl', 'Q'],
    description: 'Flushes settings, unregisters Win32 hotkeys, and exits Pen 11 (global by default; yields to active apps in Safe Mode).'
  }
];

export class ShortcutsManager {
  constructor() {
    this.tableBody = null;
    this.searchInput = null;
    this.chipContainer = null;
    this.activeCategory = 'all';
    this.searchQuery = '';
  }

  /**
   * Initializes interactive search & filter table in the DOM
   * @param {{ tableBody: HTMLElement, searchInput?: HTMLElement, chipContainer?: HTMLElement }} elements
   */
  initTable(elements) {
    this.tableBody = elements.tableBody;
    this.searchInput = elements.searchInput || null;
    this.chipContainer = elements.chipContainer || null;

    if (this.searchInput) {
      this.searchInput.addEventListener('input', (e) => {
        this.searchQuery = e.target.value.toLowerCase().trim();
        this.renderTable();
      });
    }

    if (this.chipContainer) {
      this.chipContainer.addEventListener('click', (e) => {
        const chip = e.target.closest('.m3-chip');
        if (!chip) return;

        this.chipContainer.querySelectorAll('.m3-chip').forEach((c) => {
          const isSelected = c === chip;
          c.classList.toggle('active', isSelected);
          c.setAttribute('aria-selected', isSelected ? 'true' : 'false');
        });
        this.activeCategory = chip.dataset.category || 'all';
        this.renderTable();
      });
    }

    this.renderTable();
  }

  renderTable() {
    if (!this.tableBody) return;

    const filtered = SHORTCUTS_DATA.filter((item) => {
      const matchCategory = this.activeCategory === 'all' || item.category === this.activeCategory;
      const chordSearch = item.chords
        ? item.chords.map((c) => c.join('+')).join(' / ')
        : item.keys.join('+');
      const matchSearch =
        !this.searchQuery ||
        item.action.toLowerCase().includes(this.searchQuery) ||
        item.description.toLowerCase().includes(this.searchQuery) ||
        item.keys.join(' ').toLowerCase().includes(this.searchQuery) ||
        chordSearch.toLowerCase().includes(this.searchQuery);
      return matchCategory && matchSearch;
    });

    const fragment = document.createDocumentFragment();

    if (filtered.length === 0) {
      const row = document.createElement('tr');
      const cell = document.createElement('td');
      cell.colSpan = 3;
      cell.className = 'shortcuts-empty-cell';

      const wrap = document.createElement('div');
      wrap.className = 'm3-flex-col m3-align-center m3-gap-sm';

      const icon = document.createElement('span');
      icon.className = 'material-symbols-rounded shortcuts-empty-icon';
      icon.setAttribute('aria-hidden', 'true');
      icon.textContent = 'search_off';

      const msg = document.createElement('p');
      msg.textContent = 'No matching keyboard shortcuts found';

      wrap.append(icon, msg);
      cell.appendChild(wrap);
      row.appendChild(cell);
      fragment.appendChild(row);
      this.tableBody.replaceChildren(fragment);
      return;
    }

    filtered.forEach((item) => {
      const row = document.createElement('tr');

      const actionCell = document.createElement('td');
      actionCell.className = 'shortcut-action';
      actionCell.textContent = item.action;

      const keysCell = document.createElement('td');
      keysCell.className = 'shortcut-keys';
      const kbdGroup = document.createElement('div');
      kbdGroup.className = 'm3-kbd-group';

      const joiner = item.separator || ' + ';
      const groups = item.chords || (item.separator ? item.keys.map((k) => [k]) : [item.keys]);
      groups.forEach((chord, cIdx) => {
        if (cIdx > 0) {
          kbdGroup.appendChild(document.createTextNode(joiner));
        }
        chord.forEach((keyLabel, kIdx) => {
          if (kIdx > 0) {
            kbdGroup.appendChild(document.createTextNode(' + '));
          }
          const kbd = document.createElement('kbd');
          kbd.textContent = keyLabel;
          kbdGroup.appendChild(kbd);
        });
      });
      keysCell.appendChild(kbdGroup);

      const descCell = document.createElement('td');
      descCell.className = 'shortcut-desc';
      descCell.textContent = item.description;

      row.append(actionCell, keysCell, descCell);
      fragment.appendChild(row);
    });

    this.tableBody.replaceChildren(fragment);
  }
}

export const shortcutsManager = new ShortcutsManager();
