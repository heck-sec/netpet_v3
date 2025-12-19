/**
 * HeckSec v3.6 - Standalone Kanban Board System
 * 
 * Features:
 * - Local Kanban boards independent of Linear/GitHub
 * - Drag-and-drop card management
 * - Multi-board support
 * - Integration with Linear, GitHub, and vault entries
 * - Offline-first with SQLite storage
 * - Real-time sync across devices
 * 
 * @module features/kanban
 */

// ============================================================================
// Constants
// ============================================================================

const DEFAULT_COLUMNS = [
  { name: 'Backlog', color: '#95a2b3', wipLimit: null },
  { name: 'Todo', color: '#e2e2e2', wipLimit: null },
  { name: 'In Progress', color: '#f2c94c', wipLimit: 3 },
  { name: 'Review', color: '#9b51e0', wipLimit: 2 },
  { name: 'Done', color: '#5e6ad2', wipLimit: null }
];

const CARD_TYPES = {
  local: 'Local Card',
  linear: 'Linear Issue',
  github: 'GitHub Issue',
  vault: 'Vault Entry'
};

// ============================================================================
// Board Management
// ============================================================================

/**
 * Create new Kanban board
 * @param {object} boardData - Board configuration
 * @returns {Promise<object>} Created board
 */
export async function createBoard(boardData) {
  const {
    name,
    description = '',
    linkedProjectType = null,  // 'linear', 'github', 'local'
    linkedProjectId = null,
    columns = DEFAULT_COLUMNS
  } = boardData;
  
  const board = {
    id: `hs_kanban_${Date.now()}`,
    name,
    description,
    linked_project_type: linkedProjectType,
    linked_project_id: linkedProjectId,
    columns: columns.map((col, idx) => ({
      id: `col_${Date.now()}_${idx}`,
      name: col.name,
      color: col.color,
      position: idx,
      wip_limit: col.wipLimit,
      cards: []
    })),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };
  
  // Store in SQLite (via API)
  await saveBoardToDatabase(board);
  
  return board;
}

/**
 * Load board from database
 * @param {string} boardId - Board ID
 * @returns {Promise<object>} Board data
 */
export async function loadBoard(boardId) {
  // Fetch from SQLite via API
  const response = await fetch(`/api/kanban/boards/${boardId}`);
  if (!response.ok) {
    throw new Error(`Failed to load board: ${response.status}`);
  }
  return await response.json();
}

/**
 * List all boards
 * @returns {Promise<array>} All boards
 */
export async function listBoards() {
  const response = await fetch('/api/kanban/boards');
  if (!response.ok) {
    throw new Error(`Failed to list boards: ${response.status}`);
  }
  return await response.json();
}

/**
 * Delete board
 * @param {string} boardId - Board ID
 */
export async function deleteBoard(boardId) {
  const response = await fetch(`/api/kanban/boards/${boardId}`, {
    method: 'DELETE'
  });
  if (!response.ok) {
    throw new Error(`Failed to delete board: ${response.status}`);
  }
}

// ============================================================================
// Column Management
// ============================================================================

/**
 * Create column in board
 * @param {string} boardId - Board ID
 * @param {object} columnData - Column configuration
 * @returns {Promise<object>} Created column
 */
export async function createColumn(boardId, columnData) {
  const {
    name,
    color = '#95a2b3',
    position = null,
    wipLimit = null
  } = columnData;
  
  const column = {
    id: `col_${Date.now()}`,
    board_id: boardId,
    name,
    color,
    position: position ?? await getNextColumnPosition(boardId),
    wip_limit: wipLimit,
    cards: []
  };
  
  await saveColumnToDatabase(column);
  return column;
}

/**
 * Update column
 * @param {string} columnId - Column ID
 * @param {object} updates - Fields to update
 */
export async function updateColumn(columnId, updates) {
  const response = await fetch(`/api/kanban/columns/${columnId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(updates)
  });
  if (!response.ok) {
    throw new Error(`Failed to update column: ${response.status}`);
  }
}

/**
 * Delete column
 * @param {string} columnId - Column ID
 */
export async function deleteColumn(columnId) {
  const response = await fetch(`/api/kanban/columns/${columnId}`, {
    method: 'DELETE'
  });
  if (!response.ok) {
    throw new Error(`Failed to delete column: ${response.status}`);
  }
}

// ============================================================================
// Card Management
// ============================================================================

/**
 * Create card in column
 * @param {string} columnId - Column ID
 * @param {object} cardData - Card data
 * @returns {Promise<object>} Created card
 */
export async function createCard(columnId, cardData) {
  const {
    title,
    description = '',
    linkedEntryId = null,
    linkedEntryType = 'local',
    assignee = null,
    labels = [],
    dueDate = null,
    position = null
  } = cardData;
  
  const card = {
    id: `card_${Date.now()}`,
    column_id: columnId,
    title,
    description,
    linked_entry_id: linkedEntryId,
    linked_entry_type: linkedEntryType,
    assignee,
    labels,
    due_date: dueDate,
    position: position ?? await getNextCardPosition(columnId),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };
  
  await saveCardToDatabase(card);
  return card;
}

/**
 * Update card
 * @param {string} cardId - Card ID
 * @param {object} updates - Fields to update
 */
export async function updateCard(cardId, updates) {
  const response = await fetch(`/api/kanban/cards/${cardId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...updates,
      updated_at: new Date().toISOString()
    })
  });
  if (!response.ok) {
    throw new Error(`Failed to update card: ${response.status}`);
  }
}

/**
 * Move card to different column
 * @param {string} cardId - Card ID
 * @param {string} targetColumnId - Target column ID
 * @param {number} position - Position in target column
 */
export async function moveCard(cardId, targetColumnId, position = null) {
  const response = await fetch(`/api/kanban/cards/${cardId}/move`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      target_column_id: targetColumnId,
      position: position ?? await getNextCardPosition(targetColumnId)
    })
  });
  if (!response.ok) {
    throw new Error(`Failed to move card: ${response.status}`);
  }
}

/**
 * Delete card
 * @param {string} cardId - Card ID
 */
export async function deleteCard(cardId) {
  const response = await fetch(`/api/kanban/cards/${cardId}`, {
    method: 'DELETE'
  });
  if (!response.ok) {
    throw new Error(`Failed to delete card: ${response.status}`);
  }
}

// ============================================================================
// Integration Functions
// ============================================================================

/**
 * Sync board with Linear project
 * @param {string} boardId - Board ID
 * @param {string} linearProjectId - Linear project entry ID
 */
export async function syncWithLinear(boardId, linearProjectId) {
  const response = await fetch(`/api/kanban/boards/${boardId}/sync/linear`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ linear_project_id: linearProjectId })
  });
  if (!response.ok) {
    throw new Error(`Failed to sync with Linear: ${response.status}`);
  }
  return await response.json();
}

/**
 * Sync board with GitHub project
 * @param {string} boardId - Board ID
 * @param {string} githubProjectId - GitHub project entry ID
 */
export async function syncWithGitHub(boardId, githubProjectId) {
  const response = await fetch(`/api/kanban/boards/${boardId}/sync/github`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ github_project_id: githubProjectId })
  });
  if (!response.ok) {
    throw new Error(`Failed to sync with GitHub: ${response.status}`);
  }
  return await response.json();
}

/**
 * Create card from vault entry
 * @param {string} columnId - Column ID
 * @param {string} entryId - Vault entry ID
 */
export async function createCardFromVaultEntry(columnId, entryId) {
  // Fetch vault entry details
  const entry = await fetchVaultEntry(entryId);
  
  return await createCard(columnId, {
    title: entry.label || entry.id,
    description: `Vault entry: ${entry.type}`,
    linkedEntryId: entryId,
    linkedEntryType: 'vault'
  });
}

// ============================================================================
// UI Rendering
// ============================================================================

/**
 * Render Kanban board in container
 * @param {object} board - Board data
 * @param {HTMLElement} container - Container element
 */
export function renderBoard(board, container) {
  container.innerHTML = '';
  container.classList.add('kanban-board');
  container.dataset.boardId = board.id;
  
  // Render columns
  board.columns.forEach(column => {
    const columnEl = createColumnElement(column);
    container.appendChild(columnEl);
  });
  
  // Enable drag and drop
  enableDragDrop(container);
  
  // Add column button
  const addColumnBtn = document.createElement('button');
  addColumnBtn.classList.add('add-column-btn');
  addColumnBtn.textContent = '+ Add Column';
  addColumnBtn.onclick = () => showAddColumnModal(board.id);
  container.appendChild(addColumnBtn);
}

/**
 * Create column element
 */
function createColumnElement(column) {
  const columnEl = document.createElement('div');
  columnEl.classList.add('kanban-column');
  columnEl.dataset.columnId = column.id;
  
  // Header
  const header = document.createElement('div');
  header.classList.add('kanban-column-header');
  header.style.borderTopColor = column.color;
  header.innerHTML = `
    <h3>${escapeHtml(column.name)}</h3>
    <div class="column-actions">
      ${column.wip_limit ? `<span class="wip-limit">${column.cards.length}/${column.wip_limit}</span>` : ''}
      <span class="card-count">${column.cards.length}</span>
    </div>
  `;
  
  // Cards container
  const cardsContainer = document.createElement('div');
  cardsContainer.classList.add('kanban-cards');
  
  column.cards.forEach(card => {
    const cardEl = createCardElement(card);
    cardsContainer.appendChild(cardEl);
  });
  
  // Add card button
  const addCardBtn = document.createElement('button');
  addCardBtn.classList.add('add-card-btn');
  addCardBtn.textContent = '+ Add Card';
  addCardBtn.onclick = () => showAddCardModal(column.id);
  
  columnEl.appendChild(header);
  columnEl.appendChild(cardsContainer);
  columnEl.appendChild(addCardBtn);
  
  return columnEl;
}

/**
 * Create card element
 */
function createCardElement(card) {
  const cardEl = document.createElement('div');
  cardEl.classList.add('kanban-card');
  cardEl.dataset.cardId = card.id;
  cardEl.draggable = true;
  
  const typeIcon = getCardTypeIcon(card.linked_entry_type);
  
  cardEl.innerHTML = `
    <div class="card-header">
      <span class="card-type">${typeIcon} ${CARD_TYPES[card.linked_entry_type]}</span>
    </div>
    <div class="card-title">${escapeHtml(card.title)}</div>
    ${card.description ? `<div class="card-description">${escapeHtml(card.description)}</div>` : ''}
    ${card.labels.length > 0 ? `
      <div class="card-labels">
        ${card.labels.map(label => `<span class="label">${escapeHtml(label)}</span>`).join('')}
      </div>
    ` : ''}
    ${card.assignee ? `<div class="card-assignee">👤 ${escapeHtml(card.assignee)}</div>` : ''}
    ${card.due_date ? `<div class="card-due-date">📅 ${formatDate(card.due_date)}</div>` : ''}
  `;
  
  cardEl.onclick = () => showCardDetails(card);
  
  return cardEl;
}

/**
 * Enable drag and drop
 */
function enableDragDrop(container) {
  let draggedCard = null;
  
  container.addEventListener('dragstart', (e) => {
    if (e.target.classList.contains('kanban-card')) {
      draggedCard = e.target;
      e.target.classList.add('dragging');
    }
  });
  
  container.addEventListener('dragend', (e) => {
    if (e.target.classList.contains('kanban-card')) {
      e.target.classList.remove('dragging');
      draggedCard = null;
    }
  });
  
  container.addEventListener('dragover', (e) => {
    e.preventDefault();
    const column = e.target.closest('.kanban-column');
    if (column && draggedCard) {
      const cardsContainer = column.querySelector('.kanban-cards');
      cardsContainer.appendChild(draggedCard);
    }
  });
  
  container.addEventListener('drop', async (e) => {
    e.preventDefault();
    const column = e.target.closest('.kanban-column');
    if (column && draggedCard) {
      const cardId = draggedCard.dataset.cardId;
      const targetColumnId = column.dataset.columnId;
      
      await moveCard(cardId, targetColumnId);
      
      // Trigger event
      const event = new CustomEvent('kanban-card-moved', {
        detail: { cardId, targetColumnId }
      });
      container.dispatchEvent(event);
    }
  });
}

// ============================================================================
// Helper Functions
// ============================================================================

function getCardTypeIcon(type) {
  const icons = {
    local: '📝',
    linear: '🎯',
    github: '🐙',
    vault: '🔐'
  };
  return icons[type] || '📝';
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

function formatDate(dateString) {
  const date = new Date(dateString);
  return date.toLocaleDateString();
}

async function getNextColumnPosition(boardId) {
  const board = await loadBoard(boardId);
  return board.columns.length;
}

async function getNextCardPosition(columnId) {
  // Fetch column and count cards
  const response = await fetch(`/api/kanban/columns/${columnId}`);
  const column = await response.json();
  return column.cards.length;
}

async function saveBoardToDatabase(board) {
  const response = await fetch('/api/kanban/boards', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(board)
  });
  if (!response.ok) {
    throw new Error(`Failed to save board: ${response.status}`);
  }
}

async function saveColumnToDatabase(column) {
  const response = await fetch('/api/kanban/columns', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(column)
  });
  if (!response.ok) {
    throw new Error(`Failed to save column: ${response.status}`);
  }
}

async function saveCardToDatabase(card) {
  const response = await fetch('/api/kanban/cards', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(card)
  });
  if (!response.ok) {
    throw new Error(`Failed to save card: ${response.status}`);
  }
}

async function fetchVaultEntry(entryId) {
  const response = await fetch(`/api/vault/entries/${entryId}`);
  if (!response.ok) {
    throw new Error(`Failed to fetch vault entry: ${response.status}`);
  }
  return await response.json();
}

function showAddColumnModal(boardId) {
  // TODO: Implement modal UI
  console.log('Show add column modal for board:', boardId);
}

function showAddCardModal(columnId) {
  // TODO: Implement modal UI
  console.log('Show add card modal for column:', columnId);
}

function showCardDetails(card) {
  // TODO: Implement card details modal
  console.log('Show card details:', card);
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  createBoard,
  loadBoard,
  listBoards,
  deleteBoard,
  createColumn,
  updateColumn,
  deleteColumn,
  createCard,
  updateCard,
  moveCard,
  deleteCard,
  syncWithLinear,
  syncWithGitHub,
  createCardFromVaultEntry,
  renderBoard,
  DEFAULT_COLUMNS,
  CARD_TYPES
};

