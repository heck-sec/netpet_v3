/**
 * HeckSec v3.8 - Core Application Controller
 * 
 * Manages:
 * - Vault unlock/lock
 * - Tab navigation
 * - Module loading
 * - Session management
 * - Notifications
 */

import { VaultCore } from './vault-core.js';
import { NotificationManager } from './notifications.js';

// =====================================================
//  APPLICATION STATE
// =====================================================

const AppState = {
  isUnlocked: false,
  masterKey: null,
  vaultData: null,
  vaultFileHandle: null, // File System Access API handle
  currentTab: 'vault',
  modules: {},
  sessionTimeout: null,
  SESSION_DURATION: 10 * 60 * 1000, // 10 minutes
};

// =====================================================
//  INITIALIZATION
// =====================================================

document.addEventListener('DOMContentLoaded', async () => {
  console.log('[HeckSec v3.8] Initializing...');
  
  // Setup unlock form
  setupUnlockForm();
  
  // Setup tab navigation
  setupTabNavigation();
  
  // Setup lock button
  setupLockButton();
  
  // Setup auto-lock
  setupAutoLock();
  
  // Check for existing session
  await checkExistingSession();
  
  console.log('[HeckSec v3.8] Ready');
});

// =====================================================
//  UNLOCK / LOCK
// =====================================================

function setupUnlockForm() {
  const form = document.getElementById('unlockForm');
  const statusEl = document.getElementById('unlockStatus');
  const selectVaultBtn = document.getElementById('selectVaultBtn');
  const vaultFilePathEl = document.getElementById('vaultFilePath');
  const vaultPathInput = document.getElementById('vaultPath');

  selectVaultBtn.addEventListener('click', async () => {
    try {
      const [fileHandle] = await window.showOpenFilePicker({
        types: [{
          description: 'Vault Files',
          accept: { 'application/json': ['.json'] }
        }],
        multiple: false
      });
      
      AppState.vaultFileHandle = fileHandle;
      const file = await fileHandle.getFile();
      vaultFilePathEl.textContent = `Selected: ${file.name}`;
    } catch (error) {
      console.error('File picker error:', error);
    }
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();

    const password = document.getElementById('masterPassword').value;
    const vaultPath = vaultPathInput.value;

    if (!password) {
      showStatus(statusEl, 'Please enter your master password', 'error');
      return;
    }

    // Check if we have either a file handle OR a path
    if (!AppState.vaultFileHandle && !vaultPath) {
      showStatus(statusEl, 'Please select a vault file or enter a path', 'error');
      return;
    }

    try {
      showStatus(statusEl, 'Unlocking vault...', 'info');

      // Initialize vault core
      const vaultCore = new VaultCore();
      let result;

      // Use file handle if available, otherwise use path
      if (AppState.vaultFileHandle) {
        result = await vaultCore.unlockWithFileHandle(password, AppState.vaultFileHandle);
      } else {
        result = await vaultCore.unlock(password, vaultPath);
      }

      // Check if vault needs initialization
      if (!result.success && result.error && result.error.includes('salt')) {
        // Vault is unencrypted, offer to initialize
        const shouldInit = confirm('This vault is not encrypted yet. Would you like to initialize it with this password?');

        if (shouldInit) {
          showStatus(statusEl, 'Initializing new encrypted vault...', 'info');

          // Initialize vault
          const initResult = await vaultCore.initializeVault(password, AppState.vaultFileHandle);

          if (initResult.success) {
            AppState.isUnlocked = true;
            AppState.masterKey = initResult.masterKey;
            AppState.vaultData = initResult.vaultData;

            // Store session
            storeSession(initResult.masterKey);

            // Show vault interface
            showVaultInterface();

            // Load initial tab
            await loadTab('vault');

            showStatus(statusEl, 'Vault initialized and unlocked successfully!', 'success');

            // Clear password field
            document.getElementById('masterPassword').value = '';

            // Start session timer
            resetSessionTimer();
          } else {
            showStatus(statusEl, initResult.error || 'Failed to initialize vault', 'error');
          }
        } else {
          showStatus(statusEl, 'Vault initialization cancelled', 'error');
        }
        return;
      }

      if (result.success) {
        AppState.isUnlocked = true;
        AppState.masterKey = result.masterKey;
        AppState.vaultData = result.vaultData;

        // Store session (encrypted in sessionStorage)
        storeSession(result.masterKey);

        // Show vault interface
        showVaultInterface();

        // Load initial tab
        await loadTab('vault');

        // Check for password notifications
        await checkPasswordNotifications();

        showStatus(statusEl, 'Vault unlocked successfully!', 'success');

        // Clear password field
        document.getElementById('masterPassword').value = '';

        // Start session timer
        resetSessionTimer();

      } else {
        showStatus(statusEl, result.error || 'Failed to unlock vault', 'error');
      }

    } catch (error) {
      console.error('[Unlock Error]', error);
      showStatus(statusEl, `Error: ${error.message}`, 'error');
    }
  });
}

function setupLockButton() {
  const lockBtn = document.getElementById('lockBtn');
  
  lockBtn.addEventListener('click', () => {
    if (confirm('Lock vault? All unsaved changes will be lost.')) {
      lockVault();
    }
  });
}

function lockVault() {
  // Clear sensitive data
  AppState.isUnlocked = false;
  AppState.masterKey = null;
  AppState.vaultData = null;
  
  // Clear session storage
  sessionStorage.removeItem('hecksec_session');
  
  // Clear session timer
  if (AppState.sessionTimeout) {
    clearTimeout(AppState.sessionTimeout);
  }
  
  // Unload all modules
  Object.keys(AppState.modules).forEach(key => {
    if (AppState.modules[key].cleanup) {
      AppState.modules[key].cleanup();
    }
  });
  AppState.modules = {};
  
  // Show unlock screen
  document.getElementById('unlockScreen').style.display = 'block';
  document.getElementById('tabPanels').style.display = 'none';
  document.getElementById('navTabs').style.display = 'none';
  document.getElementById('lockBtn').style.display = 'none';
  
  // Update lock status
  const lockStatus = document.getElementById('lockStatus');
  lockStatus.textContent = '🔒 Locked';
  lockStatus.className = 'lock-status locked';
  
  console.log('[HeckSec] Vault locked');
}

function showVaultInterface() {
  document.getElementById('unlockScreen').style.display = 'none';
  document.getElementById('tabPanels').style.display = 'block';
  document.getElementById('navTabs').style.display = 'flex';
  document.getElementById('lockBtn').style.display = 'block';
  
  // Update lock status
  const lockStatus = document.getElementById('lockStatus');
  lockStatus.textContent = '🔓 Unlocked';
  lockStatus.className = 'lock-status unlocked';
}

// =====================================================
//  TAB NAVIGATION
// =====================================================

function setupTabNavigation() {
  const tabButtons = document.querySelectorAll('.nav-tab');
  
  tabButtons.forEach(btn => {
    btn.addEventListener('click', async () => {
      const tabName = btn.dataset.tab;
      
      if (!AppState.isUnlocked) {
        console.warn('[Tab Navigation] Vault is locked');
        return;
      }
      
      // Update active states
      tabButtons.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      
      // Switch panels
      const panels = document.querySelectorAll('.tab-panel');
      panels.forEach(p => p.classList.remove('active'));
      document.getElementById(`${tabName}-panel`).classList.add('active');
      
      // Load tab content
      await loadTab(tabName);
      
      // Reset session timer on activity
      resetSessionTimer();
    });
  });
}

async function loadTab(tabName) {
  AppState.currentTab = tabName;
  
  // Check if module already loaded
  if (AppState.modules[tabName]) {
    console.log(`[Tab] ${tabName} already loaded`);
    if (AppState.modules[tabName].refresh) {
      await AppState.modules[tabName].refresh();
    }
    return;
  }
  
  console.log(`[Tab] Loading ${tabName}...`);
  
  try {
    let module;
    
    switch (tabName) {
      case 'vault':
        module = await import('../modules/vault-module.js');
        AppState.modules.vault = await module.initVaultModule(AppState);
        break;
        
      case 'password-manager':
        module = await import('../modules/password-manager-module.js');
        AppState.modules['password-manager'] = await module.initPasswordManagerModule(AppState);
        break;
        
      case 'share':
        module = await import('../modules/share-module.js');
        AppState.modules.share = await module.initShareModule(AppState);
        break;
        
      case 'profile':
        module = await import('../modules/profile-module.js');
        AppState.modules.profile = await module.initProfileModule(AppState);
        break;
        
      case 'intelligence':
        module = await import('../modules/intelligence-module.js');
        AppState.modules.intelligence = await module.initIntelligenceModule(AppState);
        break;
        
      default:
        console.error(`[Tab] Unknown tab: ${tabName}`);
    }
    
    console.log(`[Tab] ${tabName} loaded successfully`);
    
  } catch (error) {
    console.error(`[Tab] Failed to load ${tabName}:`, error);
    const panel = document.getElementById(`${tabName}-panel`);
    panel.innerHTML = `
      <div style="text-align: center; padding: 3rem; color: var(--accent-danger);">
        <h3>Failed to load module</h3>
        <p>${error.message}</p>
        <button class="btn btn-secondary" onclick="location.reload()">Reload Page</button>
      </div>
    `;
  }
}

// =====================================================
//  SESSION MANAGEMENT
// =====================================================

function storeSession(masterKey) {
  // Store encrypted session token
  const sessionData = {
    timestamp: Date.now(),
    // In production, encrypt this properly
    token: btoa(JSON.stringify({ key: 'session_active' }))
  };
  
  sessionStorage.setItem('hecksec_session', JSON.stringify(sessionData));
}

async function checkExistingSession() {
  const sessionData = sessionStorage.getItem('hecksec_session');
  
  if (!sessionData) {
    return;
  }
  
  try {
    const session = JSON.parse(sessionData);
    const age = Date.now() - session.timestamp;
    
    // Check if session is still valid (within 10 minutes)
    if (age < AppState.SESSION_DURATION) {
      console.log('[Session] Found valid session');
      // Could auto-unlock here if we stored the key securely
      // For now, just show a message
      const statusEl = document.getElementById('unlockStatus');
      showStatus(statusEl, 'Previous session found. Please unlock again.', 'info');
      statusEl.style.display = 'block';
    } else {
      sessionStorage.removeItem('hecksec_session');
    }
  } catch (error) {
    console.error('[Session] Invalid session data:', error);
    sessionStorage.removeItem('hecksec_session');
  }
}

function setupAutoLock() {
  // Lock vault after 10 minutes of inactivity
  const resetTimer = () => {
    if (AppState.sessionTimeout) {
      clearTimeout(AppState.sessionTimeout);
    }
    
    if (AppState.isUnlocked) {
      AppState.sessionTimeout = setTimeout(() => {
        console.log('[Auto-Lock] Session expired');
        NotificationManager.show('Session expired. Vault locked for security.', 'warning');
        lockVault();
      }, AppState.SESSION_DURATION);
    }
  };
  
  // Reset timer on user activity
  ['mousedown', 'keydown', 'scroll', 'touchstart'].forEach(event => {
    document.addEventListener(event, resetTimer, true);
  });
}

function resetSessionTimer() {
  if (AppState.sessionTimeout) {
    clearTimeout(AppState.sessionTimeout);
  }
  
  if (AppState.isUnlocked) {
    AppState.sessionTimeout = setTimeout(() => {
      console.log('[Auto-Lock] Session expired');
      NotificationManager.show('Session expired. Vault locked for security.', 'warning');
      lockVault();
    }, AppState.SESSION_DURATION);
  }
}

// =====================================================
//  NOTIFICATIONS
// =====================================================

async function checkPasswordNotifications() {
  try {
    // Check for passwords needing rotation
    const response = await fetch('/api/vault/audit/expired');
    const data = await response.json();
    
    if (data.count > 0) {
      const badge = document.getElementById('passwordNotifications');
      badge.textContent = data.count;
      badge.style.display = 'flex';
      
      NotificationManager.show(
        `${data.count} password(s) need rotation`,
        'warning',
        () => {
          // Switch to password manager tab
          document.querySelector('[data-tab="password-manager"]').click();
        }
      );
    }
  } catch (error) {
    console.error('[Notifications] Failed to check password status:', error);
  }
}

// =====================================================
//  UTILITY FUNCTIONS
// =====================================================

function showStatus(element, message, type = 'info') {
  element.textContent = message;
  element.className = `status-message ${type}`;
  element.style.display = 'block';
  
  // Auto-hide success messages after 3 seconds
  if (type === 'success') {
    setTimeout(() => {
      element.style.display = 'none';
    }, 3000);
  }
}

// Export for use in modules
export { AppState, lockVault, resetSessionTimer };

