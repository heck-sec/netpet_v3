/**
 * HeckSec Stealth Mode Module
 * Controls UI visibility, logging, clipboard operations, and entry masking
 */

let stealthMode = false;
let stealthPassphrase = null;
let clipboardWipeTimer = null;
let autoLockTimer = null;

const STEALTH_CONFIG = {
  clipboardWipeDelay: 20000, // 20 seconds
  autoLockDelay: 600000, // 10 minutes
  maskChar: '•',
  stealthTitle: 'USB Tools',
  normalTitle: 'HeckSec Vault'
};

// Initialize stealth mode
export function initStealth() {
  console.log('[Stealth] Initializing stealth mode system...');
  
  // Load stealth state from localStorage
  const savedState = localStorage.getItem('hecksec-stealth-enabled');
  if (savedState === 'true') {
    enableStealth(false); // Don't require passphrase on init
  }
  
  // Setup keyboard shortcut (Ctrl+Shift+H)
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.shiftKey && e.key === 'H') {
      e.preventDefault();
      toggleStealth();
    }
  });
  
  // Setup auto-lock timer
  resetAutoLockTimer();
  
  // Setup activity listeners
  ['mousedown', 'keydown', 'touchstart'].forEach(event => {
    document.addEventListener(event, resetAutoLockTimer);
  });
  
  console.log('[Stealth] Stealth mode initialized');
}

// Toggle stealth mode
export function toggleStealth() {
  if (stealthMode) {
    disableStealth();
  } else {
    enableStealth(true);
  }
}

// Enable stealth mode
export function enableStealth(requirePassphrase = true) {
  if (requirePassphrase && !stealthPassphrase) {
    const passphrase = prompt('Enter stealth mode passphrase (leave empty for none):');
    if (passphrase !== null) {
      stealthPassphrase = passphrase || null;
    } else {
      return; // User cancelled
    }
  }
  
  stealthMode = true;
  localStorage.setItem('hecksec-stealth-enabled', 'true');
  
  // Apply stealth UI
  applyStealthUI();
  
  // Disable logging
  disableLogging();
  
  // Disable clipboard operations
  disableClipboard();
  
  // Mask all visible entries
  maskAllEntries();
  
  // Change document title
  document.title = STEALTH_CONFIG.stealthTitle;
  
  console.log('[Stealth] Stealth mode ENABLED');
  showStealthNotification('🕶️ Stealth Mode Activated', 'stealth');
}

// Disable stealth mode
export function disableStealth() {
  if (stealthPassphrase) {
    const input = prompt('Enter stealth passphrase to exit:');
    if (input !== stealthPassphrase) {
      alert('Incorrect passphrase');
      return;
    }
  }
  
  stealthMode = false;
  localStorage.setItem('hecksec-stealth-enabled', 'false');
  
  // Restore normal UI
  restoreNormalUI();
  
  // Enable logging
  enableLogging();
  
  // Enable clipboard operations
  enableClipboard();
  
  // Unmask entries
  unmaskAllEntries();
  
  // Restore document title
  document.title = STEALTH_CONFIG.normalTitle;
  
  console.log('[Stealth] Stealth mode DISABLED');
  showStealthNotification('👁️ Normal Mode Restored', 'normal');
}

// Apply stealth UI transformations
function applyStealthUI() {
  document.body.classList.add('stealth-mode');
  
  // Hide sensitive elements
  const sensitiveElements = document.querySelectorAll('.lunar-banner, .vault-stats, .changelog-display');
  sensitiveElements.forEach(el => el.style.display = 'none');
  
  // Change theme to minimal
  document.documentElement.style.setProperty('--accent-primary', '#666666');
  document.documentElement.style.setProperty('--accent-secondary', '#888888');
  document.documentElement.style.setProperty('--text-accent', '#999999');
  
  // Hide animations
  document.body.style.animation = 'none';
  const container = document.querySelector('.container');
  if (container) container.style.animation = 'none';
}

// Restore normal UI
function restoreNormalUI() {
  document.body.classList.remove('stealth-mode');
  
  // Show sensitive elements
  const sensitiveElements = document.querySelectorAll('.lunar-banner, .vault-stats, .changelog-display');
  sensitiveElements.forEach(el => el.style.display = '');
  
  // Restore theme from localStorage
  const savedTheme = localStorage.getItem('hecksec-theme');
  if (savedTheme) {
    try {
      const theme = JSON.parse(savedTheme);
      Object.keys(theme).forEach(key => {
        document.documentElement.style.setProperty(`--${key}`, theme[key]);
      });
    } catch (err) {
      console.error('[Stealth] Error restoring theme:', err);
    }
  }
  
  // Restore animations
  document.body.style.animation = '';
  const container = document.querySelector('.container');
  if (container) container.style.animation = '';
}

// Mask all entries
function maskAllEntries() {
  const entryElements = document.querySelectorAll('.entry-item');
  entryElements.forEach(el => {
    el.classList.add('masked');
    const passwordField = el.querySelector('.entry-password');
    if (passwordField) {
      passwordField.textContent = STEALTH_CONFIG.maskChar.repeat(12);
    }
  });
}

// Unmask all entries
function unmaskAllEntries() {
  const entryElements = document.querySelectorAll('.entry-item');
  entryElements.forEach(el => {
    el.classList.remove('masked');
  });
}

// Disable logging
function disableLogging() {
  if (window.vaultData && window.vaultData.meta) {
    window.vaultData.meta.loggingEnabled = false;
  }
}

// Enable logging
function enableLogging() {
  if (window.vaultData && window.vaultData.meta) {
    window.vaultData.meta.loggingEnabled = true;
  }
}

// Disable clipboard operations
function disableClipboard() {
  document.addEventListener('copy', preventClipboard);
  document.addEventListener('cut', preventClipboard);
}

// Enable clipboard operations
function enableClipboard() {
  document.removeEventListener('copy', preventClipboard);
  document.removeEventListener('cut', preventClipboard);
}

// Prevent clipboard operations
function preventClipboard(e) {
  if (stealthMode) {
    e.preventDefault();
    console.log('[Stealth] Clipboard operation blocked');
  }
}

// Copy to clipboard with auto-wipe
export function secureCopy(text) {
  if (stealthMode) {
    console.log('[Stealth] Clipboard operations disabled in stealth mode');
    return false;
  }
  
  navigator.clipboard.writeText(text).then(() => {
    console.log('[Stealth] Copied to clipboard, will wipe in', STEALTH_CONFIG.clipboardWipeDelay / 1000, 'seconds');
    
    // Clear any existing timer
    if (clipboardWipeTimer) {
      clearTimeout(clipboardWipeTimer);
    }
    
    // Set new wipe timer
    clipboardWipeTimer = setTimeout(() => {
      navigator.clipboard.writeText('').then(() => {
        console.log('[Stealth] Clipboard wiped');
      });
    }, STEALTH_CONFIG.clipboardWipeDelay);
    
    return true;
  }).catch(err => {
    console.error('[Stealth] Clipboard copy failed:', err);
    return false;
  });
}

// Reset auto-lock timer
function resetAutoLockTimer() {
  if (autoLockTimer) {
    clearTimeout(autoLockTimer);
  }
  
  autoLockTimer = setTimeout(() => {
    console.log('[Stealth] Auto-lock triggered');
    if (typeof window.lockVault === 'function') {
      window.lockVault();
    }
  }, STEALTH_CONFIG.autoLockDelay);
}

// Show stealth notification
function showStealthNotification(message, type) {
  const notification = document.createElement('div');
  notification.className = `stealth-notification stealth-notification-${type}`;
  notification.textContent = message;
  notification.style.cssText = `
    position: fixed;
    top: 20px;
    right: 20px;
    background: ${type === 'stealth' ? '#333' : 'var(--bg-secondary)'};
    border: 2px solid ${type === 'stealth' ? '#666' : 'var(--accent-primary)'};
    color: ${type === 'stealth' ? '#999' : 'var(--text-primary)'};
    padding: 15px 20px;
    border-radius: 4px;
    z-index: 10000;
    animation: fadeIn 0.3s ease-out;
  `;
  
  document.body.appendChild(notification);
  
  setTimeout(() => {
    notification.style.animation = 'fadeOut 0.3s ease-out';
    setTimeout(() => notification.remove(), 300);
  }, 2000);
}

// Get stealth status
export function getStealthStatus() {
  return {
    enabled: stealthMode,
    hasPassphrase: stealthPassphrase !== null,
    clipboardEnabled: !stealthMode,
    loggingEnabled: !stealthMode
  };
}

// Export for global access
window.HeckSecStealth = {
  init: initStealth,
  toggle: toggleStealth,
  enable: enableStealth,
  disable: disableStealth,
  secureCopy: secureCopy,
  getStatus: getStealthStatus
};

