/**
 * HeckSec Bookmarklets
 * These are the actual bookmarklet code snippets that users drag to their toolbar
 */

// HECKSEC SAVE Bookmarklet
// Captures credentials from the current page and sends to vault
export const BOOKMARKLET_SAVE = `javascript:(function(){
  const VAULT_URL = 'http://localhost:8080';
  
  function findCredentialFields() {
    const inputs = document.querySelectorAll('input');
    let username = '';
    let password = '';
    
    inputs.forEach(input => {
      const type = input.type.toLowerCase();
      const name = (input.name || '').toLowerCase();
      const id = (input.id || '').toLowerCase();
      const placeholder = (input.placeholder || '').toLowerCase();
      
      // Find username field
      if (!username && (
        type === 'email' ||
        type === 'text' && (
          name.includes('user') || name.includes('email') || name.includes('login') ||
          id.includes('user') || id.includes('email') || id.includes('login') ||
          placeholder.includes('user') || placeholder.includes('email') || placeholder.includes('login')
        )
      )) {
        username = input.value;
      }
      
      // Find password field
      if (!password && type === 'password') {
        password = input.value;
      }
    });
    
    return { username, password };
  }
  
  const creds = findCredentialFields();
  
  if (!creds.username && !creds.password) {
    alert('❌ No credentials found on this page');
    return;
  }
  
  // Open vault in new window if not already open
  const vaultWindow = window.open(VAULT_URL, 'HeckSecVault', 'width=900,height=700');
  
  // Wait for vault to load, then send message
  setTimeout(() => {
    vaultWindow.postMessage({
      type: 'HECKSEC_SAVE',
      data: {
        origin: window.location.hostname,
        url: window.location.href,
        username: creds.username,
        password: creds.password,
        notes: 'Captured from: ' + window.location.href
      }
    }, VAULT_URL);
    
    alert('✅ Credentials sent to HeckSec Vault');
  }, 1000);
})();`;

// HECKSEC FILL Bookmarklet
// Requests credentials from vault and fills them into the current page
export const BOOKMARKLET_FILL = `javascript:(function(){
  const VAULT_URL = 'http://localhost:8080';
  
  function fillCredentials(username, password) {
    const inputs = document.querySelectorAll('input');
    let filled = false;
    
    inputs.forEach(input => {
      const type = input.type.toLowerCase();
      const name = (input.name || '').toLowerCase();
      const id = (input.id || '').toLowerCase();
      
      // Fill username
      if (username && !filled && (
        type === 'email' ||
        type === 'text' && (
          name.includes('user') || name.includes('email') || name.includes('login') ||
          id.includes('user') || id.includes('email') || id.includes('login')
        )
      )) {
        input.value = username;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
      }
      
      // Fill password
      if (password && type === 'password') {
        input.value = password;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
        filled = true;
      }
    });
    
    return filled;
  }
  
  // Listen for response from vault
  window.addEventListener('message', function handler(event) {
    if (event.origin !== VAULT_URL) return;
    
    if (event.data.type === 'HECKSEC_FILL_RESPONSE') {
      window.removeEventListener('message', handler);
      
      if (event.data.success) {
        const filled = fillCredentials(event.data.data.username, event.data.data.password);
        if (filled) {
          alert('✅ Credentials filled from HeckSec Vault');
        } else {
          alert('⚠️ Could not find fields to fill');
        }
      } else {
        alert('❌ ' + (event.data.error || 'Failed to get credentials'));
      }
    }
  });
  
  // Open vault in new window if not already open
  const vaultWindow = window.open(VAULT_URL, 'HeckSecVault', 'width=900,height=700');
  
  // Wait for vault to load, then send request
  setTimeout(() => {
    vaultWindow.postMessage({
      type: 'HECKSEC_FILL',
      data: {
        origin: window.location.hostname,
        url: window.location.href
      }
    }, VAULT_URL);
  }, 1000);
})();`;

// HECKSEC PING Bookmarklet
// Checks if vault is unlocked
export const BOOKMARKLET_PING = `javascript:(function(){
  const VAULT_URL = 'http://localhost:8080';
  
  window.addEventListener('message', function handler(event) {
    if (event.origin !== VAULT_URL) return;
    
    if (event.data.type === 'HECKSEC_PONG') {
      window.removeEventListener('message', handler);
      
      if (event.data.unlocked) {
        alert('✅ HeckSec Vault is UNLOCKED and ready');
      } else {
        alert('🔒 HeckSec Vault is LOCKED');
      }
    }
  });
  
  const vaultWindow = window.open(VAULT_URL, 'HeckSecVault', 'width=900,height=700');
  
  setTimeout(() => {
    vaultWindow.postMessage({
      type: 'HECKSEC_PING'
    }, VAULT_URL);
  }, 500);
})();`;

// Generate bookmarklet HTML
export function generateBookmarkletHTML(name, code) {
  // Minify the code (remove comments and extra whitespace)
  const minified = code
    .replace(/\/\*[\s\S]*?\*\//g, '') // Remove multi-line comments
    .replace(/\/\/.*/g, '') // Remove single-line comments
    .replace(/\s+/g, ' ') // Collapse whitespace
    .trim();
  
  return `<a href="${minified}" class="bookmarklet-link" draggable="true">${name}</a>`;
}

// Copy bookmarklet code to clipboard
export function copyBookmarkletCode(code) {
  const minified = code
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/\/\/.*/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  
  navigator.clipboard.writeText(minified).then(() => {
    alert('✅ Bookmarklet code copied to clipboard!');
  }).catch(err => {
    console.error('Failed to copy:', err);
    alert('❌ Failed to copy bookmarklet code');
  });
}

// Export for global access
window.HeckSecBookmarklets = {
  SAVE: BOOKMARKLET_SAVE,
  FILL: BOOKMARKLET_FILL,
  PING: BOOKMARKLET_PING,
  generateHTML: generateBookmarkletHTML,
  copyCode: copyBookmarkletCode
};

