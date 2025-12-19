/**
 * HeckSec Journal Module
 * Handles project updates, changelog entries, and AI context logging
 */

import { getLunarContext } from './utils/lunar-utils.js';

// Journal state
let journalEntries = [];
let currentProject = null;

// Initialize journal
export function initJournal() {
  console.log('[Journal] Initializing journal system...');
  
  // Load journal from vault data
  if (window.vaultData && window.vaultData.journal) {
    journalEntries = window.vaultData.journal;
  } else {
    journalEntries = [];
  }
  
  console.log('[Journal] Loaded', journalEntries.length, 'journal entries');
}

// Add journal entry
export function addJournalEntry(data) {
  const entry = {
    id: generateId(),
    timestamp: new Date().toISOString(),
    type: data.type || 'note', // note, update, changelog, context
    project: data.project || currentProject || 'general',
    title: data.title || '',
    content: data.content || '',
    tags: data.tags || [],
    importance: data.importance || 'normal', // low, normal, high, critical
    lunarContext: getLunarContext(),
    relatedContextId: data.relatedContextId || null,
    metadata: data.metadata || {}
  };
  
  journalEntries.unshift(entry); // Add to beginning
  
  // Save to vault
  saveJournalToVault();
  
  console.log('[Journal] Entry added:', entry.id);
  
  return entry;
}

// Update journal entry
export function updateJournalEntry(id, updates) {
  const index = journalEntries.findIndex(e => e.id === id);
  
  if (index === -1) {
    console.error('[Journal] Entry not found:', id);
    return null;
  }
  
  journalEntries[index] = {
    ...journalEntries[index],
    ...updates,
    updatedAt: new Date().toISOString()
  };
  
  saveJournalToVault();
  
  console.log('[Journal] Entry updated:', id);
  
  return journalEntries[index];
}

// Delete journal entry
export function deleteJournalEntry(id) {
  const index = journalEntries.findIndex(e => e.id === id);
  
  if (index === -1) {
    console.error('[Journal] Entry not found:', id);
    return false;
  }
  
  journalEntries.splice(index, 1);
  saveJournalToVault();
  
  console.log('[Journal] Entry deleted:', id);
  
  return true;
}

// Get journal entries with filters
export function getJournalEntries(filters = {}) {
  let filtered = [...journalEntries];
  
  // Filter by type
  if (filters.type) {
    filtered = filtered.filter(e => e.type === filters.type);
  }
  
  // Filter by project
  if (filters.project) {
    filtered = filtered.filter(e => e.project === filters.project);
  }
  
  // Filter by tag
  if (filters.tag) {
    filtered = filtered.filter(e => e.tags && e.tags.includes(filters.tag));
  }
  
  // Filter by importance
  if (filters.importance) {
    filtered = filtered.filter(e => e.importance === filters.importance);
  }
  
  // Filter by lunar phase
  if (filters.lunarPhase) {
    filtered = filtered.filter(e => 
      e.lunarContext && e.lunarContext.moonPhase === filters.lunarPhase
    );
  }
  
  // Filter by date range
  if (filters.startDate) {
    filtered = filtered.filter(e => new Date(e.timestamp) >= new Date(filters.startDate));
  }
  
  if (filters.endDate) {
    filtered = filtered.filter(e => new Date(e.timestamp) <= new Date(filters.endDate));
  }
  
  // Search in content
  if (filters.search) {
    const searchLower = filters.search.toLowerCase();
    filtered = filtered.filter(e => 
      e.title.toLowerCase().includes(searchLower) ||
      e.content.toLowerCase().includes(searchLower) ||
      (e.tags && e.tags.some(tag => tag.toLowerCase().includes(searchLower)))
    );
  }
  
  return filtered;
}

// Get journal entry by ID
export function getJournalEntry(id) {
  return journalEntries.find(e => e.id === id);
}

// Get all projects
export function getProjects() {
  const projects = new Set();
  journalEntries.forEach(entry => {
    if (entry.project) {
      projects.add(entry.project);
    }
  });
  return Array.from(projects).sort();
}

// Get all tags
export function getTags() {
  const tags = new Set();
  journalEntries.forEach(entry => {
    if (entry.tags) {
      entry.tags.forEach(tag => tags.add(tag));
    }
  });
  return Array.from(tags).sort();
}

// Set current project
export function setCurrentProject(project) {
  currentProject = project;
  localStorage.setItem('hecksec-current-project', project);
  console.log('[Journal] Current project set to:', project);
}

// Get current project
export function getCurrentProject() {
  if (!currentProject) {
    currentProject = localStorage.getItem('hecksec-current-project') || 'general';
  }
  return currentProject;
}

// Export journal as JSON
export function exportJournal(filters = {}) {
  const entries = getJournalEntries(filters);
  
  const exportData = {
    version: '2.0',
    exportDate: new Date().toISOString(),
    filters: filters,
    entries: entries
  };
  
  const dataStr = JSON.stringify(exportData, null, 2);
  const dataBlob = new Blob([dataStr], { type: 'application/json' });
  const url = URL.createObjectURL(dataBlob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `hecksec-journal-${Date.now()}.json`;
  link.click();
  
  console.log('[Journal] Exported', entries.length, 'entries');
}

// Import journal from JSON
export function importJournal(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    
    reader.onload = (event) => {
      try {
        const data = JSON.parse(event.target.result);
        
        if (!data.entries || !Array.isArray(data.entries)) {
          throw new Error('Invalid journal format');
        }
        
        // Merge entries (avoid duplicates by ID)
        const existingIds = new Set(journalEntries.map(e => e.id));
        let importedCount = 0;
        
        data.entries.forEach(entry => {
          if (!existingIds.has(entry.id)) {
            journalEntries.push(entry);
            importedCount++;
          }
        });
        
        // Sort by timestamp
        journalEntries.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
        
        saveJournalToVault();
        
        console.log('[Journal] Imported', importedCount, 'new entries');
        resolve(importedCount);
        
      } catch (err) {
        console.error('[Journal] Import failed:', err);
        reject(err);
      }
    };
    
    reader.onerror = () => reject(reader.error);
    reader.readAsText(file);
  });
}

// Generate timeline view
export function generateTimeline(filters = {}) {
  const entries = getJournalEntries(filters);
  
  // Group by date
  const timeline = {};
  
  entries.forEach(entry => {
    const date = new Date(entry.timestamp).toLocaleDateString();
    
    if (!timeline[date]) {
      timeline[date] = [];
    }
    
    timeline[date].push(entry);
  });
  
  return timeline;
}

// Save journal to vault data
function saveJournalToVault() {
  if (window.vaultData) {
    window.vaultData.journal = journalEntries;
    
    // Trigger vault save
    if (typeof window.saveVaultData === 'function') {
      window.saveVaultData();
    }
  }
}

// Generate unique ID
function generateId() {
  return `journal_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
}

// Quick add modal
export function showQuickAddModal() {
  const modal = document.createElement('div');
  modal.className = 'journal-modal';
  modal.innerHTML = `
    <div class="journal-modal-content">
      <h3>📝 Quick Journal Entry</h3>
      <input type="text" id="quickJournalTitle" placeholder="Title" />
      <textarea id="quickJournalContent" placeholder="Content" rows="5"></textarea>
      <input type="text" id="quickJournalTags" placeholder="Tags (comma-separated)" />
      <select id="quickJournalImportance">
        <option value="low">Low</option>
        <option value="normal" selected>Normal</option>
        <option value="high">High</option>
        <option value="critical">Critical</option>
      </select>
      <div class="journal-modal-buttons">
        <button onclick="window.saveQuickJournal()">Save</button>
        <button onclick="window.closeQuickJournal()">Cancel</button>
      </div>
    </div>
  `;
  
  document.body.appendChild(modal);
  document.getElementById('quickJournalTitle').focus();
}

// Export for global access
window.HeckSecJournal = {
  init: initJournal,
  add: addJournalEntry,
  update: updateJournalEntry,
  delete: deleteJournalEntry,
  get: getJournalEntry,
  getAll: getJournalEntries,
  getProjects: getProjects,
  getTags: getTags,
  setProject: setCurrentProject,
  getProject: getCurrentProject,
  export: exportJournal,
  import: importJournal,
  timeline: generateTimeline,
  quickAdd: showQuickAddModal
};

