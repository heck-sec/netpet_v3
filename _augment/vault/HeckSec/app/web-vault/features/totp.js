/**
 * HeckSec v3 - TOTP Authenticator Module
 * Generates time-based one-time passwords (2FA codes)
 * Supports QR code scanning, manual entry, and backup codes
 */

// =====================================================
//  TOTP GENERATION (RFC 6238)
// =====================================================

/**
 * Generate a TOTP code from a secret key
 * @param {string} secret - Base32 encoded secret key
 * @param {object} options - TOTP configuration
 * @returns {object} { code, timeRemaining }
 */
export async function generateTOTP(secret, options = {}) {
  const {
    algorithm = 'SHA-1',
    digits = 6,
    period = 30
  } = options;

  try {
    // Decode base32 secret
    const secretBytes = base32Decode(secret);
    
    // Get current time step
    const timeStep = Math.floor(Date.now() / 1000 / period);
    
    // Generate HMAC
    const hmac = await generateHMAC(secretBytes, timeStep, algorithm);
    
    // Extract dynamic binary code (DBC)
    const offset = hmac[hmac.length - 1] & 0x0f;
    const code = (
      ((hmac[offset] & 0x7f) << 24) |
      ((hmac[offset + 1] & 0xff) << 16) |
      ((hmac[offset + 2] & 0xff) << 8) |
      (hmac[offset + 3] & 0xff)
    ) % Math.pow(10, digits);
    
    // Format code with leading zeros
    const formattedCode = String(code).padStart(digits, '0');
    
    // Calculate time remaining
    const timeRemaining = period - (Math.floor(Date.now() / 1000) % period);
    
    return {
      code: formattedCode,
      timeRemaining,
      expiresAt: Date.now() + (timeRemaining * 1000)
    };
  } catch (error) {
    console.error('[TOTP] Generation failed:', error);
    throw new Error('Failed to generate TOTP code');
  }
}

/**
 * Generate HMAC for TOTP
 */
async function generateHMAC(secret, counter, algorithm) {
  const algoMap = {
    'SHA-1': 'SHA-1',
    'SHA-256': 'SHA-256',
    'SHA-512': 'SHA-512'
  };
  
  // Convert counter to 8-byte buffer
  const counterBuffer = new ArrayBuffer(8);
  const counterView = new DataView(counterBuffer);
  counterView.setBigUint64(0, BigInt(counter), false);
  
  // Import key
  const key = await crypto.subtle.importKey(
    'raw',
    secret,
    { name: 'HMAC', hash: algoMap[algorithm] },
    false,
    ['sign']
  );
  
  // Generate HMAC
  const signature = await crypto.subtle.sign('HMAC', key, counterBuffer);
  return new Uint8Array(signature);
}

/**
 * Decode base32 string to bytes
 */
function base32Decode(base32) {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const cleanInput = base32.toUpperCase().replace(/[^A-Z2-7]/g, '');
  
  let bits = '';
  for (let i = 0; i < cleanInput.length; i++) {
    const val = alphabet.indexOf(cleanInput[i]);
    if (val === -1) continue;
    bits += val.toString(2).padStart(5, '0');
  }
  
  const bytes = new Uint8Array(Math.floor(bits.length / 8));
  for (let i = 0; i < bytes.length; i++) {
    bytes[i] = parseInt(bits.substr(i * 8, 8), 2);
  }
  
  return bytes;
}

// =====================================================
//  QR CODE PARSING
// =====================================================

/**
 * Parse TOTP secret from QR code image
 * @param {File|Blob|ImageData} imageSource - QR code image
 * @returns {object} Parsed TOTP configuration
 */
export async function parseQRCode(imageSource) {
  try {
    // Convert image to ImageData if needed
    const imageData = await getImageData(imageSource);
    
    // Use jsQR library to decode (must be loaded separately)
    if (typeof jsQR === 'undefined') {
      throw new Error('jsQR library not loaded');
    }
    
    const code = jsQR(imageData.data, imageData.width, imageData.height);
    
    if (!code) {
      throw new Error('No QR code found in image');
    }
    
    // Parse otpauth:// URL
    return parseOTPAuthURL(code.data);
  } catch (error) {
    console.error('[TOTP] QR parsing failed:', error);
    throw error;
  }
}

/**
 * Parse otpauth:// URL format
 * Example: otpauth://totp/GitHub:user@example.com?secret=JBSWY3DPEHPK3PXP&issuer=GitHub
 */
function parseOTPAuthURL(url) {
  if (!url.startsWith('otpauth://totp/')) {
    throw new Error('Invalid OTP URL format');
  }
  
  const urlObj = new URL(url);
  const pathParts = urlObj.pathname.substring(1).split(':');
  
  const issuer = pathParts[0] || urlObj.searchParams.get('issuer') || 'Unknown';
  const account = pathParts[1] || urlObj.searchParams.get('account') || '';
  const secret = urlObj.searchParams.get('secret');
  
  if (!secret) {
    throw new Error('No secret found in OTP URL');
  }
  
  return {
    secret,
    issuer,
    account,
    algorithm: urlObj.searchParams.get('algorithm') || 'SHA1',
    digits: parseInt(urlObj.searchParams.get('digits') || '6'),
    period: parseInt(urlObj.searchParams.get('period') || '30')
  };
}

/**
 * Convert image source to ImageData
 */
async function getImageData(source) {
  if (source instanceof ImageData) {
    return source;
  }
  
  // Create canvas
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  
  // Load image
  const img = await loadImage(source);
  canvas.width = img.width;
  canvas.height = img.height;
  
  // Draw and extract ImageData
  ctx.drawImage(img, 0, 0);
  return ctx.getImageData(0, 0, canvas.width, canvas.height);
}

/**
 * Load image from File/Blob
 */
function loadImage(source) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    
    if (source instanceof File || source instanceof Blob) {
      img.src = URL.createObjectURL(source);
    } else if (typeof source === 'string') {
      img.src = source;
    } else {
      reject(new Error('Invalid image source'));
    }
  });
}

// =====================================================
//  VALIDATION
// =====================================================

/**
 * Validate TOTP secret key
 */
export function validateTOTPSecret(secret) {
  const cleanSecret = secret.toUpperCase().replace(/[^A-Z2-7]/g, '');
  
  if (cleanSecret.length < 16) {
    return { valid: false, error: 'Secret too short (minimum 16 characters)' };
  }
  
  if (!/^[A-Z2-7]+$/.test(cleanSecret)) {
    return { valid: false, error: 'Invalid characters (use A-Z and 2-7 only)' };
  }
  
  return { valid: true, cleanSecret };
}

/**
 * Verify TOTP code against secret
 */
export async function verifyTOTP(secret, code, options = {}) {
  const { window = 1 } = options; // Allow 1 time step before/after
  
  for (let i = -window; i <= window; i++) {
    const timeStep = Math.floor(Date.now() / 1000 / 30) + i;
    const generated = await generateTOTP(secret, { ...options, timeStep });
    
    if (generated.code === code) {
      return true;
    }
  }
  
  return false;
}

// =====================================================
//  BACKUP CODES
// =====================================================

/**
 * Generate backup codes for account recovery
 */
export function generateBackupCodes(count = 10) {
  const codes = [];
  
  for (let i = 0; i < count; i++) {
    // Generate 8-digit code
    const code = Math.floor(10000000 + Math.random() * 90000000);
    codes.push(String(code));
  }
  
  return codes;
}

/**
 * Format backup codes for display
 */
export function formatBackupCodes(codes) {
  return codes.map((code, i) => {
    const formatted = code.match(/.{1,4}/g).join('-');
    return `${String(i + 1).padStart(2, '0')}. ${formatted}`;
  }).join('\n');
}

// =====================================================
//  UI HELPERS
// =====================================================

/**
 * Format TOTP code for display (e.g., "123 456")
 */
export function formatTOTPCode(code) {
  if (code.length === 6) {
    return `${code.substring(0, 3)} ${code.substring(3)}`;
  }
  return code;
}

/**
 * Create countdown timer for TOTP
 */
export function createTOTPTimer(callback, period = 30) {
  let intervalId;
  
  const update = () => {
    const timeRemaining = period - (Math.floor(Date.now() / 1000) % period);
    callback(timeRemaining);
    
    // Regenerate code when timer expires
    if (timeRemaining === period) {
      callback(period, true); // Signal regeneration
    }
  };
  
  // Initial update
  update();
  
  // Update every second
  intervalId = setInterval(update, 1000);
  
  return {
    stop: () => clearInterval(intervalId)
  };
}

/**
 * Copy TOTP code to clipboard with auto-clear
 */
export async function copyTOTPToClipboard(code, autoClearSeconds = 20) {
  try {
    await navigator.clipboard.writeText(code);
    
    // Auto-clear after timeout
    if (autoClearSeconds > 0) {
      setTimeout(async () => {
        try {
          const current = await navigator.clipboard.readText();
          if (current === code) {
            await navigator.clipboard.writeText('');
            console.log('[TOTP] Clipboard auto-cleared');
          }
        } catch (err) {
          // Ignore clipboard read errors
        }
      }, autoClearSeconds * 1000);
    }
    
    return true;
  } catch (error) {
    console.error('[TOTP] Clipboard copy failed:', error);
    return false;
  }
}

// =====================================================
//  EXPORT
// =====================================================

export default {
  generateTOTP,
  parseQRCode,
  validateTOTPSecret,
  verifyTOTP,
  generateBackupCodes,
  formatBackupCodes,
  formatTOTPCode,
  createTOTPTimer,
  copyTOTPToClipboard
};

