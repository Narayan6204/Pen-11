/**
 * shortcuts.js
 * Pen 11 Keyboard Shortcuts Data & Interactive Search / Category Filter Matrix.
 */

export const SHORTCUTS_DATA = [
  {
    category: 'Drawing Tools',
    action: 'Use Pen',
    keys: ['Ctrl', '1'],
    description: 'Choose the Pen and draw on screen.'
  },
  {
    category: 'Drawing Tools',
    action: 'Use Highlighter',
    keys: ['Ctrl', '2'],
    description: 'Choose the Highlighter.'
  },
  {
    category: 'Drawing Tools',
    action: 'Use Eraser',
    keys: ['Ctrl', '3'],
    description: 'Choose the Eraser.'
  },
  {
    category: 'Selection & Smart Objects',
    action: 'Select Drawings',
    keys: ['Ctrl', 'Alt', 'S'],
    description: 'Select drawings to move, resize, recolor, or delete them.'
  },
  {
    category: 'Canvas Controls',
    action: 'Hide or Show Drawings',
    keys: ['Ctrl', 'Shift', '1'],
    description: 'Hide or show your drawings without deleting them.'
  },
  {
    category: 'Canvas Controls',
    action: 'Click Through to the App',
    keys: ['Ctrl', 'Shift', '2'],
    description: 'Send clicks to the app underneath your drawings.'
  },
  {
    category: 'Canvas Controls',
    action: 'Undo',
    keys: ['Ctrl', 'Z'],
    description: 'Undo your last drawing or change.'
  },
  {
    category: 'Canvas Controls',
    action: 'Redo',
    keys: ['Ctrl', 'Y', 'Ctrl', 'Shift', 'Z'],
    chords: [['Ctrl', 'Y'], ['Ctrl', 'Shift', 'Z']],
    separator: ' / ',
    description: 'Redo the change you just undid.'
  },
  {
    category: 'Canvas Controls',
    action: 'Clear Screen',
    keys: ['Ctrl', 'Shift', 'C'],
    description: 'Clear drawings from the screen. You can undo this.'
  },
  {
    category: 'Canvas Controls',
    action: 'Change Background',
    keys: ['Ctrl', 'B'],
    description: 'Switch between a clear screen, whiteboard, and blackboard.'
  },
  {
    category: 'Styling & Sizing',
    action: 'Open Color Palette',
    keys: ['Ctrl', 'P'],
    description: 'Open or close the color choices.'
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
