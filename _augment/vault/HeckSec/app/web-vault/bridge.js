/**
 * HeckSec Bridge Module
 * Handles communication between bookmarklets and the vault UI via postMessage
 */

// Bridge state
let bridgeEnabled = true;
let pendingSaveRequest = null;
let pendingFillRequest = null;

// Initialize bridge listener
export function initBridge() {
  console.log('[Bridge] Initializing HeckSec Bridge...');
  
  window.addEventListener('message', handleBridgeMessage);
  
  // Notify that bridge is ready
  window.postMessage({
    type: 'HECKSEC_BRIDGE_READY',
    timestamp: Date.now()
  }, '*');
  
  console.log('[Bridge] Bridge ready for bookmarklet communication');
}

// Handle incoming messages from bookmarklets
function handleBridgeMessage(event) {
  // Only accept messages from same origin for security
  if (event.origin !== window.location.origin) {
    return;
  }
  
  const message = event.data;
  
  if (!message || !message.type || !message.type.startsWith('HECKSEC_')) {
    return;
  }
  
  console.log('[Bridge] Received message:', message.type);
  
  switch (message.type) {
    case 'HECKSEC_SAVE':
      handleSaveRequest(message.data);
      break;
      
    case 'HECKSEC_FILL':
      handleFillRequest(message.data);
      break;
      
    case 'HECKSEC_PING':
      handlePingRequest();
      break;
      
    default:
      console.warn('[Bridge] Unknown message type:', message.type);
  }
}

// Handle save request from bookmarklet
export function handleSaveRequest(data) {
  if (!bridgeEnabled) {
    console.warn('[Bridge] Bridge is disabled, ignoring save request');
    return;
  }
  
  console.log('[Bridge] Save request received:', data);
  
  pendingSaveRequest = {
    origin: data.origin || window.location.hostname,
    url: data.url || window.location.href,
    username: data.username || '',
    password: data.password || '',
    notes: data.notes || '',
    timestamp: Date.now()
  };
  
  // Show save modal
  showSaveModal(pendingSaveRequest);
  
  // Send acknowledgment
  window.postMessage({
    type: 'HECKSEC_SAVE_ACK',
    success: true,
    timestamp: Date.now()
  }, '*');
}

// Handle fill request from bookmarklet
export function handleFillRequest(data) {
  if (!bridgeEnabled) {
    console.warn('[Bridge] Bridge is disabled, ignoring fill request');
    return;
  }
  
  console.log('[Bridge] Fill request received:', data);
  
  const origin = data.origin || window.location.hostname;
  
  // Find matching entries
  const matches = findEntriesByOrigin(origin);
  
  if (matches.length === 0) {
    window.postMessage({
      type: 'HECKSEC_FILL_RESPONSE',
      success: false,
      error: 'No credentials found for this site',
      timestamp: Date.now()
    }, '*');
    return;
  }
  
  // If single match, auto-fill
  if (matches.length === 1) {
    sendFillResponse(matches[0]);
    return;
  }
  
  // Multiple matches - show selection modal
  showFillSelectionModal(matches, origin);
}

// Handle ping request (check if vault is unlocked)
function handlePingRequest() {
  const isUnlocked = window.vaultUnlocked || false;
  
  window.postMessage({
    type: 'HECKSEC_PONG',
    unlocked: isUnlocked,
    version: '2.0',
    timestamp: Date.now()
  }, '*');
}

// Show save modal in vault UI
function showSaveModal(data) {
  // Switch to Add New tab
  if (typeof window.switchTab === 'function') {
    window.switchTab('add');
  }
  
  // Pre-fill form
  const labelInput = document.getElementById('entryLabel');
  const originInput = document.getElementById('entryOrigin');
  const usernameInput = document.getElementById('entryUsername');
  const passwordInput = document.getElementById('entryPassword');
  const notesInput = document.getElementById('entryNotes');
  
  if (labelInput) labelInput.value = data.origin || '';
  if (originInput) originInput.value = data.origin || '';
  if (usernameInput) usernameInput.value = data.username || '';
  if (passwordInput) passwordInput.value = data.password || '';
  if (notesInput) notesInput.value = data.notes || `Saved from: ${data.url}\nTimestamp: ${new Date(data.timestamp).toLocaleString()}`;
  
  // Show notification
  showBridgeNotification('📥 Credentials received from bookmarklet', 'success');
}

// Show fill selection modal
function showFillSelectionModal(matches, origin) {
  const modal = document.createElement('div');
  modal.className = 'bridge-modal';
  modal.innerHTML = `
    <div class="bridge-modal-content">
      <h3>🔑 Select Credentials for ${origin}</h3>
      <div class="bridge-modal-list">
        ${matches.map((entry, index) => `
          <div class="bridge-modal-item" onclick="window.selectFillEntry(${index})">
            <strong>${entry.label}</strong>
            ${entry.username ? `<br><small>${entry.username}</small>` : ''}
          </div>
        `).join('')}
      </div>
      <button onclick="window.closeFillModal()">Cancel</button>
    </div>
  `;
  
  document.body.appendChild(modal);
  
  // Store matches for selection
  window.fillMatches = matches;
}

// Send fill response to bookmarklet
function sendFillResponse(entry) {
  // Decrypt entry
  if (typeof window.decryptEntry === 'function') {
    window.decryptEntry(entry).then(decrypted => {
      window.postMessage({
        type: 'HECKSEC_FILL_RESPONSE',
        success: true,
        data: {
          username: decrypted.username || '',
          password: decrypted.password || '',
          origin: entry.origin
        },
        timestamp: Date.now()
      }, '*');
      
      showBridgeNotification('🔑 Credentials sent to page', 'success');
    }).catch(err => {
      console.error('[Bridge] Decryption failed:', err);
      window.postMessage({
        type: 'HECKSEC_FILL_RESPONSE',
        success: false,
        error: 'Failed to decrypt credentials',
        timestamp: Date.now()
      }, '*');
    });
  }
}

// Find entries by origin
function findEntriesByOrigin(origin) {
  if (!window.vaultData || !window.vaultData.entries) {
    return [];
  }
  
  return window.vaultData.entries.filter(entry => {
    if (!entry.origin) return false;
    
    // Exact match
    if (entry.origin === origin) return true;
    
    // Domain match (e.g., "github.com" matches "www.github.com")
    const entryDomain = entry.origin.replace(/^(https?:\/\/)?(www\.)?/, '');
    const requestDomain = origin.replace(/^(https?:\/\/)?(www\.)?/, '');
    
    return entryDomain === requestDomain;
  });
}

// Show bridge notification
function showBridgeNotification(message, type = 'info') {
  const notification = document.createElement('div');
  notification.className = `bridge-notification bridge-notification-${type}`;
  notification.textContent = message;
  notification.style.cssText = `
    position: fixed;
    top: 20px;
    right: 20px;
    background: var(--bg-secondary);
    border: 2px solid var(--accent-primary);
    color: var(--text-primary);
    padding: 15px 20px;
    border-radius: 4px;
    box-shadow: 0 0 20px var(--shadow-color);
    z-index: 10000;
    animation: slideIn 0.3s ease-out;
  `;
  
  document.body.appendChild(notification);
  
  setTimeout(() => {
    notification.style.animation = 'slideOut 0.3s ease-out';
    setTimeout(() => notification.remove(), 300);
  }, 3000);
}

// Enable/disable bridge
export function setBridgeEnabled(enabled) {
  bridgeEnabled = enabled;
  console.log(`[Bridge] Bridge ${enabled ? 'enabled' : 'disabled'}`);
}

// Get bridge status
export function getBridgeStatus() {
  return {
    enabled: bridgeEnabled,
    pendingSave: pendingSaveRequest !== null,
    pendingFill: pendingFillRequest !== null
  };
}

// Export for global access
window.HeckSecBridge = {
  init: initBridge,
  handleSave: handleSaveRequest,
  handleFill: handleFillRequest,
  setEnabled: setBridgeEnabled,
  getStatus: getBridgeStatus
};

