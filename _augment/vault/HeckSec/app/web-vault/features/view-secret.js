/**
 * HeckSec v3 - View Secret Module
 * Timed secret viewing with auto-hide and clipboard management
 * Security-focused: secrets are only visible for a limited time
 */

// =====================================================
//  CONSTANTS
// =====================================================

const DEFAULT_VIEW_DURATION = 30; // seconds
const DEFAULT_CLIPBOARD_DURATION = 20; // seconds
const WARNING_THRESHOLD = 5; // seconds before hiding

// =====================================================
//  SECRET VIEWING
// =====================================================

/**
 * Show secret with automatic hide timer
 * @param {string} secret - The secret to display
 * @param {HTMLElement} element - Element to display secret in
 * @param {object} options - Configuration options
 * @returns {object} Control object with stop() method
 */
export function viewSecretTimed(secret, element, options = {}) {
  const {
    duration = DEFAULT_VIEW_DURATION,
    onExpire = null,
    onWarning = null,
    showCountdown = true,
    maskOnBlur = true
  } = options;
  
  let timeoutId;
  let intervalId;
  let remainingTime = duration;
  let isVisible = true;
  
  // Display secret
  element.textContent = secret;
  element.classList.add('secret-visible');
  
  // Create countdown display if requested
  let countdownElement;
  if (showCountdown) {
    countdownElement = createCountdownDisplay(remainingTime);
    element.parentElement.appendChild(countdownElement);
  }
  
  // Update countdown every second
  intervalId = setInterval(() => {
    remainingTime--;
    
    if (countdownElement) {
      updateCountdown(countdownElement, remainingTime);
    }
    
    // Warning threshold
    if (remainingTime === WARNING_THRESHOLD && onWarning) {
      onWarning(remainingTime);
    }
    
    // Expired
    if (remainingTime <= 0) {
      hideSecret();
    }
  }, 1000);
  
  // Auto-hide after duration
  timeoutId = setTimeout(() => {
    hideSecret();
  }, duration * 1000);
  
  // Hide on window blur if requested
  let blurHandler;
  if (maskOnBlur) {
    blurHandler = () => {
      if (isVisible) {
        element.textContent = '••••••••';
        element.classList.add('secret-masked');
      }
    };
    
    const focusHandler = () => {
      if (isVisible) {
        element.textContent = secret;
        element.classList.remove('secret-masked');
      }
    };
    
    window.addEventListener('blur', blurHandler);
    window.addEventListener('focus', focusHandler);
  }
  
  // Hide secret function
  function hideSecret() {
    if (!isVisible) return;
    
    isVisible = false;
    element.textContent = '••••••••';
    element.classList.remove('secret-visible');
    element.classList.add('secret-hidden');
    
    if (countdownElement) {
      countdownElement.remove();
    }
    
    clearTimeout(timeoutId);
    clearInterval(intervalId);
    
    if (blurHandler) {
      window.removeEventListener('blur', blurHandler);
    }
    
    if (onExpire) {
      onExpire();
    }
  }
  
  // Return control object
  return {
    stop: hideSecret,
    extend: (additionalSeconds) => {
      remainingTime += additionalSeconds;
      clearTimeout(timeoutId);
      timeoutId = setTimeout(hideSecret, remainingTime * 1000);
    },
    getRemainingTime: () => remainingTime
  };
}

/**
 * Create countdown display element
 */
function createCountdownDisplay(seconds) {
  const div = document.createElement('div');
  div.className = 'secret-countdown';
  div.innerHTML = `
    <span class="countdown-icon">⏱️</span>
    <span class="countdown-time">${seconds}s</span>
    <span class="countdown-label">remaining</span>
  `;
  return div;
}

/**
 * Update countdown display
 */
function updateCountdown(element, seconds) {
  const timeSpan = element.querySelector('.countdown-time');
  if (timeSpan) {
    timeSpan.textContent = `${seconds}s`;
    
    // Add warning class when time is low
    if (seconds <= WARNING_THRESHOLD) {
      element.classList.add('countdown-warning');
    }
  }
}

// =====================================================
//  CLIPBOARD MANAGEMENT
// =====================================================

/**
 * Copy secret to clipboard with auto-clear
 * @param {string} secret - Secret to copy
 * @param {object} options - Configuration options
 * @returns {Promise<object>} Result with success status
 */
export async function copySecretToClipboard(secret, options = {}) {
  const {
    duration = DEFAULT_CLIPBOARD_DURATION,
    onCopy = null,
    onClear = null,
    showNotification = true
  } = options;
  
  try {
    // Copy to clipboard
    await navigator.clipboard.writeText(secret);
    
    if (onCopy) {
      onCopy();
    }
    
    if (showNotification) {
      showCopyNotification(duration);
    }
    
    // Schedule auto-clear
    const clearId = setTimeout(async () => {
      try {
        const current = await navigator.clipboard.readText();
        if (current === secret) {
          await navigator.clipboard.writeText('');
          
          if (onClear) {
            onClear();
          }
          
          if (showNotification) {
            showClearNotification();
          }
        }
      } catch (err) {
        // Ignore clipboard read errors (permission issues)
        console.warn('[ViewSecret] Clipboard auto-clear skipped:', err.message);
      }
    }, duration * 1000);
    
    return {
      success: true,
      clearId,
      cancel: () => clearTimeout(clearId)
    };
  } catch (error) {
    console.error('[ViewSecret] Clipboard copy failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

/**
 * Show copy notification
 */
function showCopyNotification(duration) {
  const notification = document.createElement('div');
  notification.className = 'clipboard-notification';
  notification.innerHTML = `
    <span class="notification-icon">✓</span>
    <span class="notification-text">Copied to clipboard</span>
    <span class="notification-timer">(auto-clear in ${duration}s)</span>
  `;
  
  document.body.appendChild(notification);
  
  setTimeout(() => {
    notification.classList.add('show');
  }, 10);
  
  setTimeout(() => {
    notification.classList.remove('show');
    setTimeout(() => notification.remove(), 300);
  }, 3000);
}

/**
 * Show clear notification
 */
function showClearNotification() {
  const notification = document.createElement('div');
  notification.className = 'clipboard-notification';
  notification.innerHTML = `
    <span class="notification-icon">🔒</span>
    <span class="notification-text">Clipboard cleared</span>
  `;
  
  document.body.appendChild(notification);
  
  setTimeout(() => {
    notification.classList.add('show');
  }, 10);
  
  setTimeout(() => {
    notification.classList.remove('show');
    setTimeout(() => notification.remove(), 300);
  }, 2000);
}

// =====================================================
//  MASKED INPUT
// =====================================================

/**
 * Create masked input field with reveal button
 * @param {string} value - Initial value
 * @param {object} options - Configuration options
 * @returns {HTMLElement} Input container element
 */
export function createMaskedInput(value, options = {}) {
  const {
    placeholder = 'Enter secret',
    revealDuration = DEFAULT_VIEW_DURATION,
    onChange = null
  } = options;
  
  const container = document.createElement('div');
  container.className = 'masked-input-container';
  
  const input = document.createElement('input');
  input.type = 'password';
  input.value = value;
  input.placeholder = placeholder;
  input.className = 'masked-input';
  
  const revealBtn = document.createElement('button');
  revealBtn.className = 'reveal-button';
  revealBtn.innerHTML = '👁️';
  revealBtn.title = 'Reveal secret';
  
  let revealControl = null;
  
  revealBtn.addEventListener('click', () => {
    if (input.type === 'password') {
      // Reveal
      input.type = 'text';
      revealBtn.innerHTML = '🙈';
      revealBtn.title = 'Hide secret';
      
      // Auto-hide after duration
      revealControl = setTimeout(() => {
        input.type = 'password';
        revealBtn.innerHTML = '👁️';
        revealBtn.title = 'Reveal secret';
      }, revealDuration * 1000);
    } else {
      // Hide
      input.type = 'password';
      revealBtn.innerHTML = '👁️';
      revealBtn.title = 'Reveal secret';
      
      if (revealControl) {
        clearTimeout(revealControl);
      }
    }
  });
  
  if (onChange) {
    input.addEventListener('input', () => onChange(input.value));
  }
  
  container.appendChild(input);
  container.appendChild(revealBtn);
  
  return container;
}

// =====================================================
//  SECURITY UTILITIES
// =====================================================

/**
 * Check if window is focused and visible
 */
export function isWindowSecure() {
  return document.hasFocus() && document.visibilityState === 'visible';
}

/**
 * Monitor window security state
 */
export function monitorWindowSecurity(onInsecure) {
  const checkSecurity = () => {
    if (!isWindowSecure()) {
      onInsecure();
    }
  };
  
  window.addEventListener('blur', checkSecurity);
  document.addEventListener('visibilitychange', checkSecurity);
  
  return {
    stop: () => {
      window.removeEventListener('blur', checkSecurity);
      document.removeEventListener('visibilitychange', checkSecurity);
    }
  };
}

/**
 * Clear all visible secrets on page
 */
export function clearAllVisibleSecrets() {
  const visibleSecrets = document.querySelectorAll('.secret-visible');
  visibleSecrets.forEach(element => {
    element.textContent = '••••••••';
    element.classList.remove('secret-visible');
    element.classList.add('secret-hidden');
  });
}

// =====================================================
//  EXPORT
// =====================================================

export default {
  viewSecretTimed,
  copySecretToClipboard,
  createMaskedInput,
  isWindowSecure,
  monitorWindowSecurity,
  clearAllVisibleSecrets
};

