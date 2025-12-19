/**
 * Password Manager UI Controller
 */

import {
  generateWordlistPassword,
  generateHybridPassword,
  generateRandomPassword,
  analyzePasswordStrength,
  getPasswordAge,
  getRiskLevel,
  getEntriesNeedingRotation,
  findDuplicates,
  findSimilarPasswords,
  saveGeneratorSettings,
  loadGeneratorSettings
} from './password-intelligence.js';

let currentMode = 'wordlist';
let currentPassword = '';
let generatorSettings = {};

// =====================================================
//  INITIALIZATION
// =====================================================

document.addEventListener('DOMContentLoaded', async () => {
  // Load settings
  generatorSettings = await loadGeneratorSettings();
  applySettings();
  
  // Setup event listeners
  setupTabs();
  setupGeneratorModes();
  setupGeneratorOptions();
  setupGeneratorActions();
  
  // Load audit data
  await loadAuditData();
  await loadPasswordManagement();
});

// =====================================================
//  TAB NAVIGATION
// =====================================================

function setupTabs() {
  const tabBtns = document.querySelectorAll('.tab-btn');
  const tabContents = document.querySelectorAll('.tab-content');
  
  tabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const tabName = btn.dataset.tab;
      
      // Update active states
      tabBtns.forEach(b => b.classList.remove('active'));
      tabContents.forEach(c => c.classList.remove('active'));
      
      btn.classList.add('active');
      document.getElementById(`${tabName}-tab`).classList.add('active');
      
      // Reload data if needed
      if (tabName === 'audit') loadAuditData();
      if (tabName === 'management') loadPasswordManagement();
    });
  });
}

// =====================================================
//  GENERATOR MODE SELECTION
// =====================================================

function setupGeneratorModes() {
  const modeBtns = document.querySelectorAll('.mode-btn');
  
  modeBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      currentMode = btn.dataset.mode;
      
      // Update active states
      modeBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      
      // Show/hide mode-specific options
      document.getElementById('wordlist-options').style.display = currentMode === 'wordlist' ? 'block' : 'none';
      document.getElementById('hybrid-options').style.display = currentMode === 'hybrid' ? 'block' : 'none';
      document.getElementById('random-options').style.display = currentMode === 'random' ? 'block' : 'none';
    });
  });
}

// =====================================================
//  GENERATOR OPTIONS
// =====================================================

function setupGeneratorOptions() {
  // Word count slider
  const wordCountSlider = document.getElementById('word-count');
  const wordCountValue = document.getElementById('word-count-value');
  wordCountSlider.addEventListener('input', (e) => {
    wordCountValue.textContent = e.target.value;
  });
  
  // Password length slider
  const lengthSlider = document.getElementById('password-length');
  const lengthValue = document.getElementById('length-value');
  lengthSlider.addEventListener('input', (e) => {
    lengthValue.textContent = e.target.value;
  });
}

// =====================================================
//  GENERATOR ACTIONS
// =====================================================

function setupGeneratorActions() {
  // Generate button
  document.getElementById('generate-btn').addEventListener('click', generatePassword);
  document.getElementById('regenerate').addEventListener('click', generatePassword);
  
  // Copy button
  document.getElementById('copy-password').addEventListener('click', async () => {
    if (currentPassword) {
      await navigator.clipboard.writeText(currentPassword);
      alert('Password copied to clipboard!');
    }
  });
  
  // Save to vault button
  document.getElementById('save-to-vault-btn').addEventListener('click', () => {
    if (currentPassword) {
      // Open vault with pre-filled password
      window.location.href = `./index.html#add-password?password=${encodeURIComponent(currentPassword)}`;
    }
  });
}

// =====================================================
//  PASSWORD GENERATION
// =====================================================

async function generatePassword() {
  try {
    let password = '';
    
    const options = {
      capitalize: document.getElementById('opt-capitalize').checked,
      leetify: document.getElementById('opt-leetify').checked,
      includeUppercase: document.getElementById('opt-uppercase').checked,
      includeLowercase: document.getElementById('opt-lowercase').checked,
      includeNumbers: document.getElementById('opt-numbers').checked,
      includeSymbols: document.getElementById('opt-symbols').checked
    };
    
    if (currentMode === 'wordlist') {
      const wordCount = parseInt(document.getElementById('word-count').value);
      password = await generateWordlistPassword({
        ...options,
        wordCount,
        separator: '',
        addNumbers: options.includeNumbers,
        addSymbols: options.includeSymbols
      });
    } else if (currentMode === 'hybrid') {
      const userWord = document.getElementById('user-word').value.trim();
      if (!userWord) {
        alert('Please enter a word or phrase for hybrid mode');
        return;
      }
      password = generateHybridPassword(userWord, {
        ...options,
        addNumbers: options.includeNumbers,
        addSymbols: options.includeSymbols
      });
    } else if (currentMode === 'random') {
      const length = parseInt(document.getElementById('password-length').value);
      password = generateRandomPassword({
        ...options,
        length
      });
    }
    
    currentPassword = password;
    
    // Display password
    document.getElementById('generated-password').textContent = password;
    
    // Analyze strength
    const analysis = await analyzePasswordStrength(password);
    updateStrengthMeter(analysis);
    
    // Save settings
    await saveGeneratorSettings({
      mode: currentMode,
      ...options
    });
    
  } catch (error) {
    console.error('Failed to generate password:', error);
    alert('Failed to generate password: ' + error.message);
  }
}

// =====================================================
//  STRENGTH METER
// =====================================================

function updateStrengthMeter(analysis) {
  const fill = document.getElementById('strength-fill');
  const label = document.getElementById('strength-label');
  const entropyLabel = document.getElementById('entropy-label');
  
  fill.className = `strength-fill ${analysis.strength}`;
  label.textContent = `Strength: ${analysis.strength.toUpperCase()} (${analysis.score}/100)`;
  entropyLabel.textContent = `Entropy: ${analysis.entropy} bits`;
  
  if (analysis.isCommon) {
    label.textContent += ' ⚠️ Common password!';
  }
}

// =====================================================
//  AUDIT DATA
// =====================================================

async function loadAuditData() {
  try {
    // Load vault entries
    const response = await fetch('/api/vault/entries');
    const entries = await response.json();
    
    // Calculate statistics
    let expiredCount = 0;
    let weakCount = 0;
    let strongCount = 0;
    
    const needingRotation = await getEntriesNeedingRotation(entries);
    expiredCount = needingRotation.length;
    
    // Analyze each password
    for (const entry of entries) {
      if (entry.type === 'password' && entry.value) {
        const analysis = await analyzePasswordStrength(entry.value);
        if (analysis.strength === 'weak') weakCount++;
        if (analysis.strength === 'strong') strongCount++;
      }
    }
    
    // Find duplicates
    const duplicates = findDuplicates(entries);
    const duplicateCount = duplicates.length;
    
    // Update summary cards
    document.getElementById('expired-count').textContent = expiredCount;
    document.getElementById('weak-count').textContent = weakCount;
    document.getElementById('duplicate-count').textContent = duplicateCount;
    document.getElementById('strong-count').textContent = strongCount;
    
    // Render audit list
    renderAuditList(needingRotation, entries);
    
  } catch (error) {
    console.error('Failed to load audit data:', error);
  }
}

function renderAuditList(needingRotation, allEntries) {
  const container = document.getElementById('audit-list');
  
  if (needingRotation.length === 0) {
    container.innerHTML = '<p style="text-align: center; color: var(--color-text-secondary);">No passwords need rotation. Great job! 🎉</p>';
    return;
  }
  
  container.innerHTML = needingRotation.map(entry => {
    const age = getPasswordAge(entry.created_at);
    const risk = getRiskLevel(entry.created_at, entry.expiry_policy);
    
    return `
      <div class="audit-item">
        <div>
          <div style="font-weight: 600;">${entry.label}</div>
          <div style="font-size: 0.875rem; color: var(--color-text-secondary);">
            Age: ${age} days | Policy: ${entry.expiry_policy || '90d'}
          </div>
        </div>
        <div style="display: flex; gap: 0.5rem; align-items: center;">
          <span class="risk-badge ${risk}">${risk.toUpperCase()}</span>
          <button class="icon-btn" onclick="rotatePassword('${entry.id}')">🔄 Rotate</button>
        </div>
      </div>
    `;
  }).join('');
}

// =====================================================
//  PASSWORD MANAGEMENT
// =====================================================

async function loadPasswordManagement() {
  try {
    const response = await fetch('/api/vault/entries');
    const entries = await response.json();
    
    const passwords = entries.filter(e => e.type === 'password');
    
    const container = document.getElementById('password-grid');
    
    if (passwords.length === 0) {
      container.innerHTML = '<p style="text-align: center; color: var(--color-text-secondary);">No passwords found. Add your first password!</p>';
      return;
    }
    
    container.innerHTML = passwords.map(entry => {
      const age = getPasswordAge(entry.created_at);
      const risk = getRiskLevel(entry.created_at, entry.expiry_policy);
      
      return `
        <div class="password-card">
          <div class="password-info">
            <div class="password-label">${entry.label}</div>
            <div class="password-meta">
              <span>Age: ${age} days</span>
              <span>Policy: ${entry.expiry_policy || '90d'}</span>
              <span class="risk-badge ${risk}">${risk.toUpperCase()}</span>
            </div>
          </div>
          <div class="password-actions">
            <button class="icon-btn" onclick="viewPassword('${entry.id}')" title="View">👁️</button>
            <button class="icon-btn" onclick="copyPassword('${entry.id}')" title="Copy">📋</button>
            <button class="icon-btn" onclick="editPassword('${entry.id}')" title="Edit">✏️</button>
            <button class="icon-btn" onclick="rotatePassword('${entry.id}')" title="Rotate">🔄</button>
          </div>
        </div>
      `;
    }).join('');
    
  } catch (error) {
    console.error('Failed to load password management:', error);
  }
}

// =====================================================
//  PASSWORD ACTIONS (Global functions)
// =====================================================

window.viewPassword = async (id) => {
  window.location.href = `./index.html#view/${id}`;
};

window.copyPassword = async (id) => {
  try {
    const response = await fetch(`/api/vault/entries/${id}`);
    const entry = await response.json();
    await navigator.clipboard.writeText(entry.value);
    alert('Password copied to clipboard!');
  } catch (error) {
    alert('Failed to copy password: ' + error.message);
  }
};

window.editPassword = async (id) => {
  window.location.href = `./index.html#edit/${id}`;
};

window.rotatePassword = async (id) => {
  if (confirm('Generate a new password for this entry?')) {
    // Generate new password
    await generatePassword();
    
    // Navigate to edit with new password
    window.location.href = `./index.html#edit/${id}?password=${encodeURIComponent(currentPassword)}`;
  }
};

// =====================================================
//  SETTINGS
// =====================================================

function applySettings() {
  if (generatorSettings.mode) {
    currentMode = generatorSettings.mode;
    document.querySelector(`.mode-btn[data-mode="${currentMode}"]`)?.classList.add('active');
  }
  
  if (generatorSettings.capitalize !== undefined) {
    document.getElementById('opt-capitalize').checked = generatorSettings.capitalize;
  }
  if (generatorSettings.leetify !== undefined) {
    document.getElementById('opt-leetify').checked = generatorSettings.leetify;
  }
  if (generatorSettings.includeUppercase !== undefined) {
    document.getElementById('opt-uppercase').checked = generatorSettings.includeUppercase;
  }
  if (generatorSettings.includeLowercase !== undefined) {
    document.getElementById('opt-lowercase').checked = generatorSettings.includeLowercase;
  }
  if (generatorSettings.includeNumbers !== undefined) {
    document.getElementById('opt-numbers').checked = generatorSettings.includeNumbers;
  }
  if (generatorSettings.includeSymbols !== undefined) {
    document.getElementById('opt-symbols').checked = generatorSettings.includeSymbols;
  }
}

