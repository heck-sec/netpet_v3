/**
 * HeckSec v3.8 - Vault Module
 * Main vault interface for viewing/managing entries
 */

export async function initVaultModule(AppState) {
  const panel = document.getElementById('vault-panel');
  
  panel.innerHTML = `
    <div class="vault-container">
      <div class="vault-header">
        <h2>🔑 Vault Entries</h2>
        <button class="btn btn-primary" id="addEntryBtn">+ Add Entry</button>
      </div>
      <div class="vault-content">
        <div class="search-bar">
          <input type="text" id="vaultSearch" placeholder="Search entries..." />
        </div>
        <div class="entries-list" id="entriesList">
          <div class="loading">Loading entries...</div>
        </div>
      </div>
    </div>
  `;

  // Load entries
  loadEntries();

  function loadEntries() {
    const entriesList = document.getElementById('entriesList');
    const entries = AppState.vaultData?.entries || [];
    
    if (entries.length === 0) {
      entriesList.innerHTML = `
        <div class="empty-state">
          <h3>No entries yet</h3>
          <p>Click "Add Entry" to create your first vault entry</p>
        </div>
      `;
      return;
    }

    entriesList.innerHTML = entries.map(entry => `
      <div class="entry-item" data-id="${entry.id}">
        <div class="entry-icon">${getEntryIcon(entry.type)}</div>
        <div class="entry-details">
          <div class="entry-title">${entry.title}</div>
          <div class="entry-subtitle">${entry.username || entry.url || ''}</div>
        </div>
        <div class="entry-actions">
          <button class="btn-icon" onclick="viewEntry('${entry.id}')">👁️</button>
          <button class="btn-icon" onclick="editEntry('${entry.id}')">✏️</button>
        </div>
      </div>
    `).join('');
  }

  function getEntryIcon(type) {
    const icons = {
      'login': '🔐',
      'note': '📝',
      'totp': '🔢',
      'file': '📁',
      'ssh': '🔑',
      'api': '🔌'
    };
    return icons[type] || '📄';
  }

  // Add global functions for entry actions
  window.viewEntry = (id) => {
    console.log('View entry:', id);
    // TODO: Implement entry viewer
  };

  window.editEntry = (id) => {
    console.log('Edit entry:', id);
    // TODO: Implement entry editor
  };

  return {
    refresh: loadEntries,
    cleanup: () => {
      delete window.viewEntry;
      delete window.editEntry;
    }
  };
}