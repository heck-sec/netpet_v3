// HeckSec Actual v3 - Enhanced Vault System
// Based on v2 with extended features: multiple secret types, file attachments, TOTP, password intelligence

let vaultFileHandle = null;
let vaultData = null;
let masterKey = null;
let currentEntry = null;
let revealedSecrets = new Set(); // Track which secrets are currently revealed
let autoHideTimers = {}; // Track auto-hide timers for revealed secrets

// =====================================================
//  FILE SYSTEM ACCESS
// =====================================================

async function selectVaultFile() {
  try {
    [vaultFileHandle] = await window.showOpenFilePicker({
      types: [{
        description: 'Vault Files',
        accept: { 'application/json': ['.json'] }
      }],
      multiple: false
    });
    
    const file = await vaultFileHandle.getFile();
    document.getElementById('vaultFilePath').textContent = `Selected: ${file.name}`;
    showStatus('unlockStatus', 'Vault file selected. Enter your master password.', 'info');
  } catch (err) {
    if (err.name !== 'AbortError') {
      showStatus('unlockStatus', `Error: ${err.message}`, 'error');
    }
  }
}

async function readVaultFile() {
  if (!vaultFileHandle) {
    throw new Error('No vault file selected');
  }
  
  const file = await vaultFileHandle.getFile();
  const contents = await file.text();
  return JSON.parse(contents);
}

async function writeVaultFile(data) {
  if (!vaultFileHandle) {
    throw new Error('No vault file selected');
  }
  
  const writable = await vaultFileHandle.createWritable();
  await writable.write(JSON.stringify(data, null, 2));
  await writable.close();
}

// =====================================================
//  CRYPTOGRAPHY
// =====================================================

async function deriveKey(password, salt) {
  const encoder = new TextEncoder();
  const passwordKey = await crypto.subtle.importKey(
    'raw',
    encoder.encode(password),
    'PBKDF2',
    false,
    ['deriveBits', 'deriveKey']
  );
  
  return await crypto.subtle.deriveKey(
    {
      name: 'PBKDF2',
      salt: salt,
      iterations: 600000,
      hash: 'SHA-256'
    },
    passwordKey,
    { name: 'AES-GCM', length: 256 },
    true,
    ['encrypt', 'decrypt']
  );
}

async function encrypt(data, key, aad = '') {
  const encoder = new TextEncoder();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  
  const encrypted = await crypto.subtle.encrypt(
    {
      name: 'AES-GCM',
      iv: iv,
      additionalData: encoder.encode(aad)
    },
    key,
    encoder.encode(JSON.stringify(data))
  );
  
  return {
    iv: Array.from(iv),
    data: Array.from(new Uint8Array(encrypted))
  };
}

async function decrypt(encryptedObj, key, aad = '') {
  const encoder = new TextEncoder();
  
  const decrypted = await crypto.subtle.decrypt(
    {
      name: 'AES-GCM',
      iv: new Uint8Array(encryptedObj.iv),
      additionalData: encoder.encode(aad)
    },
    key,
    new Uint8Array(encryptedObj.data)
  );
  
  const decoder = new TextDecoder();
  return JSON.parse(decoder.decode(decrypted));
}

// =====================================================
//  VAULT OPERATIONS
// =====================================================

async function unlockVault() {
  const password = document.getElementById('masterPassword').value;
  
  if (!vaultFileHandle) {
    showStatus('unlockStatus', 'Please select a vault file first', 'error');
    return;
  }
  
  if (!password) {
    showStatus('unlockStatus', 'Please enter your master password', 'error');
    return;
  }
  
  try {
    showStatus('unlockStatus', 'Unlocking vault...', 'info');
    
    vaultData = await readVaultFile();
    
    // Initialize vault structure if needed
    if (!vaultData.entries) vaultData.entries = [];
    if (!vaultData.projects) vaultData.projects = [];
    if (!vaultData.attachments) vaultData.attachments = [];
    
    // For new vaults, initialize with first password
    if (vaultData.entries.length === 0) {
      const salt = crypto.getRandomValues(new Uint8Array(16));
      vaultData.salt = Array.from(salt);
      vaultData.version = '3.0';
      masterKey = await deriveKey(password, salt);
      
      await writeVaultFile(vaultData);
      
      showStatus('unlockStatus', 'New vault initialized!', 'success');
    } else {
      // Decrypt existing vault
      const salt = new Uint8Array(vaultData.salt);
      masterKey = await deriveKey(password, salt);
      
      // Try to decrypt first entry to verify password
      if (vaultData.entries.length > 0) {
        try {
          await decrypt(vaultData.entries[0].encrypted, masterKey, vaultData.entries[0].origin || '');
        } catch (err) {
          showStatus('unlockStatus', 'Incorrect password', 'error');
          return;
        }
      }
    }
    
    // Switch to vault screen
    document.getElementById('unlockScreen').classList.remove('active');
    document.getElementById('vaultScreen').classList.add('active');
    
    renderEntries();
    updateStats();
    
  } catch (err) {
    showStatus('unlockStatus', `Error: ${err.message}`, 'error');
  }
}

function lockVault() {
  vaultFileHandle = null;
  vaultData = null;
  masterKey = null;
  revealedSecrets.clear();
  
  // Clear all auto-hide timers
  Object.values(autoHideTimers).forEach(timer => clearTimeout(timer));
  autoHideTimers = {};
  
  document.getElementById('vaultScreen').classList.remove('active');
  document.getElementById('unlockScreen').classList.add('active');
  document.getElementById('masterPassword').value = '';
  document.getElementById('vaultFilePath').textContent = '';
}

async function saveEntry() {
  const type = document.getElementById('entryType').value;
  const label = document.getElementById('entryLabel').value;
  const origin = document.getElementById('entryOrigin').value;
  const username = document.getElementById('entryUsername').value;
  const secret = document.getElementById('entrySecret').value;
  const notes = document.getElementById('entryNotes').value;
  const project = document.getElementById('entryProject')?.value || '';
  const tags = document.getElementById('entryTags')?.value || '';
  
  if (!label || !secret) {
    showStatus('saveStatus', 'Label and secret are required', 'error');
    return;
  }
  
  try {
    const entry = {
      id: generateId(),
      type: type,
      label: label,
      origin: origin,
      username: username,
      notes: notes,
      project: project,
      tags: tags.split(',').map(t => t.trim()).filter(t => t),
      created: new Date().toISOString(),
      modified: new Date().toISOString(),
      accessed: null,
      expiresAt: null // Can be set for password expiration warnings
    };
    
    // Encrypt the secret
    const encrypted = await encrypt({ secret: secret }, masterKey, origin);
    
    const vaultEntry = {
      ...entry,
      encrypted: encrypted
    };
    
    delete vaultEntry.secret;
    
    vaultData.entries.push(vaultEntry);
    await writeVaultFile(vaultData);
    
    // Log to audit
    logVaultEvent('created', entry.id, label, origin);
    
    showStatus('saveStatus', 'Entry saved successfully!', 'success');
    
    // Clear form
    document.getElementById('entryLabel').value = '';
    document.getElementById('entryOrigin').value = '';
    document.getElementById('entryUsername').value = '';
    document.getElementById('entrySecret').value = '';
    document.getElementById('entryNotes').value = '';
    if (document.getElementById('entryProject')) document.getElementById('entryProject').value = '';
    if (document.getElementById('entryTags')) document.getElementById('entryTags').value = '';
    
    renderEntries();
    updateStats();
    
  } catch (err) {
    showStatus('saveStatus', `Error: ${err.message}`, 'error');
  }
}

function renderEntries() {
  const entryList = document.getElementById('entryList');

  if (!vaultData.entries || vaultData.entries.length === 0) {
    entryList.innerHTML = '<p style="color: var(--text-secondary); text-align: center; padding: 40px;">No entries yet. Add your first entry!</p>';
    return;
  }

  // Get filter settings
  const filterType = document.getElementById('filterType')?.value || 'all';
  const filterProject = document.getElementById('filterProject')?.value || 'all';

  let filteredEntries = vaultData.entries;

  if (filterType !== 'all') {
    filteredEntries = filteredEntries.filter(e => e.type === filterType);
  }

  if (filterProject !== 'all') {
    filteredEntries = filteredEntries.filter(e => e.project === filterProject);
  }

  entryList.innerHTML = filteredEntries.map(entry => {
    const typeIcon = getTypeIcon(entry.type);
    const projectBadge = entry.project ? `<span class="project-badge">${escapeHtml(entry.project)}</span>` : '';

    return `
      <div class="entry-item" data-entry-id="${entry.id}">
        <div class="entry-header" onclick="viewEntry('${entry.id}')">
          <h3>${typeIcon} ${escapeHtml(entry.label)}</h3>
          ${projectBadge}
        </div>
        <p class="entry-meta">
          ${entry.type} • ${entry.origin || 'No origin'}
          ${entry.username ? `• ${escapeHtml(entry.username)}` : ''}
        </p>
        <div class="entry-actions">
          <button onclick="event.stopPropagation(); toggleSecretVisibility('${entry.id}')" class="btn-icon" title="View Secret">
            <span id="eye-${entry.id}">👁️</span>
          </button>
          <button onclick="event.stopPropagation(); quickCopySecret('${entry.id}')" class="btn-icon" title="Copy Secret">
            📋
          </button>
          <button onclick="event.stopPropagation(); shareEntry('${entry.id}')" class="btn-icon" title="Share">
            🔗
          </button>
        </div>
        <div id="secret-display-${entry.id}" class="secret-display hidden"></div>
      </div>
    `;
  }).join('');
}

function getTypeIcon(type) {
  const icons = {
    'password': '🔑',
    'api_key': '🔐',
    'ssh_key': '🗝️',
    'totp': '⏱️',
    'recovery_phrase': '📝',
    'note': '📄',
    'file': '📎',
    'crypto_wallet': '💰'
  };
  return icons[type] || '🔒';
}

async function toggleSecretVisibility(entryId) {
  const entry = vaultData.entries.find(e => e.id === entryId);
  if (!entry) return;

  const displayEl = document.getElementById(`secret-display-${entryId}`);
  const eyeEl = document.getElementById(`eye-${entryId}`);

  if (revealedSecrets.has(entryId)) {
    // Hide the secret
    displayEl.classList.add('hidden');
    displayEl.textContent = '';
    revealedSecrets.delete(entryId);
    eyeEl.textContent = '👁️';

    // Clear auto-hide timer
    if (autoHideTimers[entryId]) {
      clearTimeout(autoHideTimers[entryId]);
      delete autoHideTimers[entryId];
    }
  } else {
    // Reveal the secret
    try {
      const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');
      displayEl.textContent = decrypted.secret;
      displayEl.classList.remove('hidden');
      revealedSecrets.add(entryId);
      eyeEl.textContent = '🙈';

      // Set auto-hide timer (10 seconds)
      autoHideTimers[entryId] = setTimeout(() => {
        toggleSecretVisibility(entryId);
      }, 10000);

      // Update accessed timestamp
      entry.accessed = new Date().toISOString();
      await writeVaultFile(vaultData);

    } catch (err) {
      alert(`Error decrypting secret: ${err.message}`);
    }
  }
}

async function quickCopySecret(entryId) {
  const entry = vaultData.entries.find(e => e.id === entryId);
  if (!entry) return;

  try {
    const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');
    await navigator.clipboard.writeText(decrypted.secret);

    // Show temporary success indicator
    const btn = event.target;
    const originalText = btn.textContent;
    btn.textContent = '✅';
    setTimeout(() => {
      btn.textContent = originalText;
    }, 1000);

    // Update accessed timestamp
    entry.accessed = new Date().toISOString();
    await writeVaultFile(vaultData);

    logVaultEvent('copied', entry.id, entry.label, entry.origin);

  } catch (err) {
    alert(`Error copying secret: ${err.message}`);
  }
}

async function viewEntry(entryId) {
  const entry = vaultData.entries.find(e => e.id === entryId);
  if (!entry) return;

  try {
    const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');
    currentEntry = { ...entry, secret: decrypted.secret };

    const typeIcon = getTypeIcon(entry.type);

    document.getElementById('modalTitle').textContent = `${typeIcon} ${entry.label}`;
    document.getElementById('modalContent').innerHTML = `
      <div class="entry-details">
        <p><strong>Type:</strong> ${entry.type}</p>
        <p><strong>Origin:</strong> ${entry.origin || 'N/A'}</p>
        <p><strong>Username:</strong> ${entry.username || 'N/A'}</p>
        ${entry.project ? `<p><strong>Project:</strong> ${entry.project}</p>` : ''}
        ${entry.tags && entry.tags.length > 0 ? `<p><strong>Tags:</strong> ${entry.tags.join(', ')}</p>` : ''}
        <p><strong>Notes:</strong> ${entry.notes || 'N/A'}</p>
        <p><strong>Created:</strong> ${new Date(entry.created).toLocaleString()}</p>
        ${entry.accessed ? `<p><strong>Last Accessed:</strong> ${new Date(entry.accessed).toLocaleString()}</p>` : ''}
      </div>
    `;

    document.getElementById('entryModal').classList.add('active');

    // Update accessed timestamp
    entry.accessed = new Date().toISOString();
    await writeVaultFile(vaultData);

    logVaultEvent('accessed', entry.id, entry.label, entry.origin);

  } catch (err) {
    alert(`Error decrypting entry: ${err.message}`);
  }
}

function copySecret() {
  if (!currentEntry) return;

  navigator.clipboard.writeText(currentEntry.secret).then(() => {
    alert('✅ Secret copied to clipboard!');
  });
}

function closeModal() {
  document.getElementById('entryModal').classList.remove('active');
  currentEntry = null;
}

function filterEntries() {
  const search = document.getElementById('searchInput').value.toLowerCase();
  const entries = document.querySelectorAll('.entry-item');

  entries.forEach(entry => {
    const text = entry.textContent.toLowerCase();
    entry.style.display = text.includes(search) ? 'block' : 'none';
  });
}

async function shareEntry(entryId) {
  const entry = vaultData.entries.find(e => e.id === entryId);
  if (!entry) return;

  // Show share modal with options
  const method = prompt('Share method:\n1. Quick Link (email)\n2. QR Code\n3. Copy to clipboard\n\nEnter 1, 2, or 3:');

  if (method === '1') {
    await shareViaEmail(entry);
  } else if (method === '2') {
    await shareViaQR(entry);
  } else if (method === '3') {
    await shareViaClipboard(entry);
  }
}

async function shareViaEmail(entry) {
  const email = prompt('Enter recipient email:');
  if (!email) return;

  const expiration = prompt('Expiration (hours):', '24');
  if (!expiration) return;

  try {
    const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');

    // Generate one-time encryption key
    const shareKey = crypto.getRandomValues(new Uint8Array(32));
    const shareKeyHex = Array.from(shareKey).map(b => b.toString(16).padStart(2, '0')).join('');

    // Encrypt with share key
    const shareEncrypted = await encrypt({ secret: decrypted.secret, label: entry.label },
      await crypto.subtle.importKey('raw', shareKey, 'AES-GCM', false, ['encrypt']),
      'share');

    // TODO: Send to Resend API
    alert(`Share link would be sent to ${email}\nExpires in ${expiration} hours\n\n(Resend integration coming soon)`);

    logVaultEvent('shared_email', entry.id, entry.label, email);

  } catch (err) {
    alert(`Error sharing: ${err.message}`);
  }
}

async function shareViaQR(entry) {
  try {
    const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');

    // Create QR payload
    const payload = {
      label: entry.label,
      secret: decrypted.secret,
      type: entry.type,
      origin: entry.origin,
      username: entry.username
    };

    alert('QR Code generation coming soon!\n\nPayload ready:\n' + JSON.stringify(payload, null, 2));

    logVaultEvent('shared_qr', entry.id, entry.label, 'qr');

  } catch (err) {
    alert(`Error generating QR: ${err.message}`);
  }
}

async function shareViaClipboard(entry) {
  try {
    const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');

    const shareText = `${entry.label}\nUsername: ${entry.username || 'N/A'}\nSecret: ${decrypted.secret}`;

    await navigator.clipboard.writeText(shareText);
    alert('✅ Entry copied to clipboard!');

    logVaultEvent('shared_clipboard', entry.id, entry.label, 'clipboard');

  } catch (err) {
    alert(`Error copying: ${err.message}`);
  }
}

// =====================================================
//  PASSWORD INTELLIGENCE
// =====================================================

function checkPasswordStrength(password) {
  let strength = 0;
  let feedback = [];

  if (password.length >= 12) strength += 2;
  else if (password.length >= 8) strength += 1;
  else feedback.push('Too short (min 8 chars)');

  if (/[a-z]/.test(password)) strength += 1;
  if (/[A-Z]/.test(password)) strength += 1;
  if (/[0-9]/.test(password)) strength += 1;
  if (/[^a-zA-Z0-9]/.test(password)) strength += 1;

  if (!/[a-z]/.test(password)) feedback.push('Add lowercase letters');
  if (!/[A-Z]/.test(password)) feedback.push('Add uppercase letters');
  if (!/[0-9]/.test(password)) feedback.push('Add numbers');
  if (!/[^a-zA-Z0-9]/.test(password)) feedback.push('Add special characters');

  const level = strength >= 5 ? 'strong' : strength >= 3 ? 'medium' : 'weak';

  return { strength, level, feedback };
}

async function checkDuplicatePasswords() {
  const passwords = new Map();
  const duplicates = [];

  for (const entry of vaultData.entries) {
    if (entry.type === 'password') {
      try {
        const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');
        const secret = decrypted.secret;

        if (passwords.has(secret)) {
          duplicates.push({
            entries: [passwords.get(secret), entry.label],
            count: passwords.get(secret).count + 1
          });
        } else {
          passwords.set(secret, { label: entry.label, count: 1 });
        }
      } catch (err) {
        console.error('Error checking password:', err);
      }
    }
  }

  return duplicates;
}

function updateStats() {
  const stats = {
    total: vaultData.entries.length,
    passwords: vaultData.entries.filter(e => e.type === 'password').length,
    apiKeys: vaultData.entries.filter(e => e.type === 'api_key').length,
    totps: vaultData.entries.filter(e => e.type === 'totp').length,
    files: vaultData.entries.filter(e => e.type === 'file').length
  };

  const statsEl = document.getElementById('vaultStats');
  if (statsEl) {
    statsEl.innerHTML = `
      <div class="stat-item">
        <span class="stat-value">${stats.total}</span>
        <span class="stat-label">Total</span>
      </div>
      <div class="stat-item">
        <span class="stat-value">${stats.passwords}</span>
        <span class="stat-label">Passwords</span>
      </div>
      <div class="stat-item">
        <span class="stat-value">${stats.apiKeys}</span>
        <span class="stat-label">API Keys</span>
      </div>
      <div class="stat-item">
        <span class="stat-value">${stats.totps}</span>
        <span class="stat-label">2FA</span>
      </div>
    `;
  }
}

// =====================================================
//  UI HELPERS
// =====================================================

function switchTab(tabName) {
  // Update tab buttons
  document.querySelectorAll('.tab').forEach(tab => tab.classList.remove('active'));
  event.target.classList.add('active');

  // Update tab content
  document.querySelectorAll('.tab-content').forEach(content => content.classList.add('hidden'));
  document.getElementById(tabName + 'Tab').classList.remove('hidden');

  // Special handling for certain tabs
  if (tabName === 'projects') {
    renderProjectsView();
  } else if (tabName === 'intelligence') {
    renderIntelligenceView();
  }
}

function showStatus(elementId, message, type) {
  const element = document.getElementById(elementId);
  element.innerHTML = `<div class="status ${type}">${message}</div>`;

  if (type === 'success') {
    setTimeout(() => {
      element.innerHTML = '';
    }, 3000);
  }
}

function generateId() {
  return 'hs_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

async function logVaultEvent(eventType, entryId, label, origin) {
  console.log('Vault event:', { eventType, entryId, label, origin, timestamp: new Date().toISOString() });

  // TODO: Call API endpoint to log to hecksec.db
  // fetch('http://localhost:5000/api/vault/log', { ... })
}

async function exportVault() {
  try {
    const blob = new Blob([JSON.stringify(vaultData, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `hecksec-vault-backup-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(url);

    alert('✅ Vault backup exported successfully!');
  } catch (err) {
    alert(`❌ Error exporting vault: ${err.message}`);
  }
}

// =====================================================
//  PROJECTS VIEW
// =====================================================

function renderProjectsView() {
  const projectsContainer = document.getElementById('projectsContainer');
  if (!projectsContainer) return;

  // Group entries by project
  const projectGroups = {};
  const noProject = [];

  vaultData.entries.forEach(entry => {
    if (entry.project) {
      if (!projectGroups[entry.project]) {
        projectGroups[entry.project] = [];
      }
      projectGroups[entry.project].push(entry);
    } else {
      noProject.push(entry);
    }
  });

  let html = '<div class="projects-grid">';

  // Render each project
  Object.keys(projectGroups).sort().forEach(projectName => {
    const entries = projectGroups[projectName];
    html += `
      <div class="project-card">
        <h3 class="project-title">${escapeHtml(projectName)}</h3>
        <p class="project-count">${entries.length} ${entries.length === 1 ? 'entry' : 'entries'}</p>
        <div class="project-entries">
          ${entries.map(e => `
            <div class="project-entry-item" onclick="viewEntry('${e.id}')">
              ${getTypeIcon(e.type)} ${escapeHtml(e.label)}
            </div>
          `).join('')}
        </div>
      </div>
    `;
  });

  // Render uncategorized
  if (noProject.length > 0) {
    html += `
      <div class="project-card uncategorized">
        <h3 class="project-title">📦 Uncategorized</h3>
        <p class="project-count">${noProject.length} ${noProject.length === 1 ? 'entry' : 'entries'}</p>
        <div class="project-entries">
          ${noProject.map(e => `
            <div class="project-entry-item" onclick="viewEntry('${e.id}')">
              ${getTypeIcon(e.type)} ${escapeHtml(e.label)}
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  html += '</div>';
  projectsContainer.innerHTML = html;
}

// =====================================================
//  INTELLIGENCE VIEW
// =====================================================

async function renderIntelligenceView() {
  const intelligenceContainer = document.getElementById('intelligenceContainer');
  if (!intelligenceContainer) return;

  intelligenceContainer.innerHTML = '<p style="color: var(--text-secondary);">Analyzing vault security...</p>';

  // Check for duplicate passwords
  const duplicates = await checkDuplicatePasswords();

  // Check for weak passwords
  const weakPasswords = [];
  for (const entry of vaultData.entries) {
    if (entry.type === 'password') {
      try {
        const decrypted = await decrypt(entry.encrypted, masterKey, entry.origin || '');
        const strength = checkPasswordStrength(decrypted.secret);
        if (strength.level === 'weak') {
          weakPasswords.push({ label: entry.label, feedback: strength.feedback });
        }
      } catch (err) {
        console.error('Error checking password strength:', err);
      }
    }
  }

  let html = '<div class="intelligence-report">';

  // Duplicates section
  html += '<div class="intelligence-section">';
  html += '<h3>🔄 Duplicate Passwords</h3>';
  if (duplicates.length > 0) {
    html += '<div class="warning-box">';
    html += `<p>Found ${duplicates.length} duplicate password(s). Consider using unique passwords for each account.</p>`;
    html += '</div>';
  } else {
    html += '<p class="success-text">✅ No duplicate passwords found!</p>';
  }
  html += '</div>';

  // Weak passwords section
  html += '<div class="intelligence-section">';
  html += '<h3>💪 Password Strength</h3>';
  if (weakPasswords.length > 0) {
    html += '<div class="warning-box">';
    html += `<p>Found ${weakPasswords.length} weak password(s):</p><ul>`;
    weakPasswords.forEach(wp => {
      html += `<li><strong>${escapeHtml(wp.label)}</strong>: ${wp.feedback.join(', ')}</li>`;
    });
    html += '</ul></div>';
  } else {
    html += '<p class="success-text">✅ All passwords are strong!</p>';
  }
  html += '</div>';

  html += '</div>';
  intelligenceContainer.innerHTML = html;
}

// =====================================================
//  INITIALIZATION
// =====================================================

// Check for File System Access API support
if (!('showOpenFilePicker' in window)) {
  document.body.innerHTML = `
    <div style="text-align: center; padding: 50px; color: var(--text-primary);">
      <h1>⚠️ Browser Not Supported</h1>
      <p>This vault requires a browser with File System Access API support.</p>
      <p>Please use Chrome, Edge, or another Chromium-based browser.</p>
    </div>
  `;
}

