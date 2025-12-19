/**
 * HeckSec v3 - Sharing Module
 * Four methods for secure secret sharing:
 * - Method A: Local Network P2P (WebRTC/WebSocket)
 * - Method B: QR Code Transfer (offline)
 * - Method C: One-Time Encrypted Links
 * - Method D: Encrypted Clipboard
 */

// =====================================================
//  METHOD A: LOCAL NETWORK P2P
// =====================================================

/**
 * Share secret via local network P2P
 * @param {object} entry - Vault entry to share
 * @param {string} recipientId - Recipient device ID
 * @returns {Promise<object>} Share result
 */
export async function shareViaP2P(entry, recipientId) {
  try {
    // Generate ephemeral key pair for this session
    const keyPair = await crypto.subtle.generateKey(
      {
        name: 'ECDH',
        namedCurve: 'P-256'
      },
      true,
      ['deriveKey']
    );
    
    // Export public key
    const publicKey = await crypto.subtle.exportKey('raw', keyPair.publicKey);
    
    // Send handshake to recipient
    const handshake = await sendP2PHandshake(recipientId, publicKey);
    
    if (!handshake.success) {
      throw new Error('P2P handshake failed');
    }
    
    // Derive shared secret
    const recipientPublicKey = await crypto.subtle.importKey(
      'raw',
      handshake.recipientPublicKey,
      { name: 'ECDH', namedCurve: 'P-256' },
      false,
      []
    );
    
    const sharedSecret = await crypto.subtle.deriveKey(
      { name: 'ECDH', public: recipientPublicKey },
      keyPair.privateKey,
      { name: 'AES-GCM', length: 256 },
      false,
      ['encrypt']
    );
    
    // Encrypt entry with shared secret
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const encrypted = await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv },
      sharedSecret,
      new TextEncoder().encode(JSON.stringify(entry))
    );
    
    // Send encrypted entry
    const result = await sendP2PData(recipientId, {
      iv: Array.from(iv),
      data: Array.from(new Uint8Array(encrypted))
    });
    
    // Log sharing event
    await logSharingEvent({
      entryId: entry.id,
      method: 'p2p',
      recipientId
    });
    
    return {
      success: true,
      method: 'p2p',
      recipientId
    };
  } catch (error) {
    console.error('[Share] P2P sharing failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

/**
 * Send P2P handshake (placeholder - implement with WebRTC/WebSocket)
 */
async function sendP2PHandshake(recipientId, publicKey) {
  // TODO: Implement actual P2P handshake
  // This would use WebRTC or WebSocket to establish connection
  return {
    success: true,
    recipientPublicKey: new Uint8Array(65) // Placeholder
  };
}

/**
 * Send P2P data (placeholder)
 */
async function sendP2PData(recipientId, data) {
  // TODO: Implement actual P2P data transfer
  return { success: true };
}

// =====================================================
//  METHOD B: QR CODE TRANSFER
// =====================================================

/**
 * Share secret via QR code
 * @param {object} entry - Vault entry to share
 * @param {object} options - QR options
 * @returns {Promise<object>} QR code data URL
 */
export async function shareViaQR(entry, options = {}) {
  const {
    expiryMinutes = 5,
    password = null
  } = options;
  
  try {
    // Generate temporary encryption key
    const tempKey = await generateTempKey(password);
    
    // Encrypt entry
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const encrypted = await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv },
      tempKey.key,
      new TextEncoder().encode(JSON.stringify(entry))
    );
    
    // Create payload
    const payload = {
      v: 3, // Version
      d: arrayToBase64(new Uint8Array(encrypted)),
      iv: arrayToBase64(iv),
      exp: Date.now() + (expiryMinutes * 60 * 1000),
      salt: password ? arrayToBase64(tempKey.salt) : null
    };
    
    // Generate QR code
    const qrData = `hecksec://share/${btoa(JSON.stringify(payload))}`;
    const qrCodeDataURL = await generateQRCode(qrData);
    
    // Log sharing event
    await logSharingEvent({
      entryId: entry.id,
      method: 'qr',
      expiresAt: new Date(payload.exp)
    });
    
    return {
      success: true,
      method: 'qr',
      qrCode: qrCodeDataURL,
      expiresAt: payload.exp
    };
  } catch (error) {
    console.error('[Share] QR sharing failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

/**
 * Scan and decrypt QR code
 */
export async function scanQRCode(qrData, password = null) {
  try {
    // Parse QR data
    if (!qrData.startsWith('hecksec://share/')) {
      throw new Error('Invalid HeckSec QR code');
    }
    
    const payloadStr = atob(qrData.replace('hecksec://share/', ''));
    const payload = JSON.parse(payloadStr);
    
    // Check expiry
    if (Date.now() > payload.exp) {
      throw new Error('QR code has expired');
    }
    
    // Derive decryption key
    const tempKey = await generateTempKey(password, base64ToArray(payload.salt));
    
    // Decrypt
    const decrypted = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: base64ToArray(payload.iv) },
      tempKey.key,
      base64ToArray(payload.d)
    );
    
    const entry = JSON.parse(new TextDecoder().decode(decrypted));
    
    return {
      success: true,
      entry
    };
  } catch (error) {
    console.error('[Share] QR scan failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

// =====================================================
//  METHOD C: ONE-TIME ENCRYPTED LINKS
// =====================================================

/**
 * Share secret via one-time link
 * @param {object} entry - Vault entry to share
 * @param {object} options - Link options
 * @returns {Promise<object>} Share link
 */
export async function shareViaLink(entry, options = {}) {
  const {
    expiryHours = 24,
    maxAccess = 1,
    requirePassword = false
  } = options;
  
  try {
    // Generate share ID
    const shareId = generateShareId();
    
    // Generate encryption key (stored in URL fragment)
    const encryptionKey = crypto.getRandomValues(new Uint8Array(32));
    const keyBase64 = arrayToBase64(encryptionKey);
    
    // Import key for encryption
    const key = await crypto.subtle.importKey(
      'raw',
      encryptionKey,
      { name: 'AES-GCM', length: 256 },
      false,
      ['encrypt']
    );
    
    // Encrypt entry
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const encrypted = await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv },
      key,
      new TextEncoder().encode(JSON.stringify(entry))
    );
    
    // Store encrypted data on server
    const response = await fetch('/api/share/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        shareId,
        encryptedData: arrayToBase64(new Uint8Array(encrypted)),
        iv: arrayToBase64(iv),
        expiresAt: new Date(Date.now() + expiryHours * 60 * 60 * 1000),
        maxAccess,
        requirePassword,
        entryId: entry.id
      })
    });
    
    if (!response.ok) {
      throw new Error('Failed to create share link');
    }
    
    // Generate share URL (key in fragment, never sent to server)
    const shareUrl = `${window.location.origin}/share/${shareId}#${keyBase64}`;
    
    // Log sharing event
    await logSharingEvent({
      entryId: entry.id,
      method: 'link',
      shareId,
      expiresAt: new Date(Date.now() + expiryHours * 60 * 60 * 1000)
    });
    
    return {
      success: true,
      method: 'link',
      shareUrl,
      shareId,
      expiresAt: Date.now() + expiryHours * 60 * 60 * 1000
    };
  } catch (error) {
    console.error('[Share] Link sharing failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

/**
 * Access one-time link
 */
export async function accessShareLink(shareId, encryptionKey) {
  try {
    // Fetch encrypted data from server
    const response = await fetch(`/api/share/${shareId}`);
    
    if (!response.ok) {
      throw new Error('Share link not found or expired');
    }
    
    const data = await response.json();
    
    // Import decryption key
    const key = await crypto.subtle.importKey(
      'raw',
      base64ToArray(encryptionKey),
      { name: 'AES-GCM', length: 256 },
      false,
      ['decrypt']
    );
    
    // Decrypt entry
    const decrypted = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: base64ToArray(data.iv) },
      key,
      base64ToArray(data.encryptedData)
    );
    
    const entry = JSON.parse(new TextDecoder().decode(decrypted));
    
    return {
      success: true,
      entry
    };
  } catch (error) {
    console.error('[Share] Link access failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

// =====================================================
//  METHOD D: ENCRYPTED CLIPBOARD
// =====================================================

/**
 * Share secret via encrypted clipboard
 * @param {object} entry - Vault entry to share
 * @param {string} recipientPublicKey - Recipient's public key (base64)
 * @returns {Promise<object>} Clipboard result
 */
export async function shareViaClipboard(entry, recipientPublicKey = null) {
  try {
    let encryptedPayload;
    
    if (recipientPublicKey) {
      // Encrypt with recipient's public key
      const publicKey = await crypto.subtle.importKey(
        'spki',
        base64ToArray(recipientPublicKey),
        { name: 'RSA-OAEP', hash: 'SHA-256' },
        false,
        ['encrypt']
      );
      
      const encrypted = await crypto.subtle.encrypt(
        { name: 'RSA-OAEP' },
        publicKey,
        new TextEncoder().encode(JSON.stringify(entry))
      );
      
      encryptedPayload = `HECKSEC:${arrayToBase64(new Uint8Array(encrypted))}`;
    } else {
      // Use password-based encryption
      const password = prompt('Enter password for clipboard encryption:');
      if (!password) {
        throw new Error('Password required');
      }
      
      const tempKey = await generateTempKey(password);
      const iv = crypto.getRandomValues(new Uint8Array(12));
      
      const encrypted = await crypto.subtle.encrypt(
        { name: 'AES-GCM', iv },
        tempKey.key,
        new TextEncoder().encode(JSON.stringify(entry))
      );
      
      encryptedPayload = `HECKSEC:${arrayToBase64(tempKey.salt)}:${arrayToBase64(iv)}:${arrayToBase64(new Uint8Array(encrypted))}`;
    }
    
    // Copy to clipboard
    await navigator.clipboard.writeText(encryptedPayload);
    
    // Log sharing event
    await logSharingEvent({
      entryId: entry.id,
      method: 'clipboard'
    });
    
    return {
      success: true,
      method: 'clipboard'
    };
  } catch (error) {
    console.error('[Share] Clipboard sharing failed:', error);
    return {
      success: false,
      error: error.message
    };
  }
}

// =====================================================
//  UTILITIES
// =====================================================

function generateShareId() {
  return 'share_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
}

async function generateTempKey(password, salt = null) {
  if (!salt) {
    salt = crypto.getRandomValues(new Uint8Array(16));
  }
  
  const passwordKey = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(password || 'default'),
    'PBKDF2',
    false,
    ['deriveKey']
  );
  
  const key = await crypto.subtle.deriveKey(
    {
      name: 'PBKDF2',
      salt,
      iterations: 100000,
      hash: 'SHA-256'
    },
    passwordKey,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt']
  );
  
  return { key, salt };
}

async function generateQRCode(data) {
  // Placeholder - use QRCode.js library
  return `data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==`;
}

async function logSharingEvent(data) {
  try {
    await fetch('/api/share/log', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  } catch (error) {
    console.warn('[Share] Failed to log event:', error);
  }
}

function arrayToBase64(array) {
  return btoa(String.fromCharCode.apply(null, array));
}

function base64ToArray(base64) {
  const binary = atob(base64);
  const array = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    array[i] = binary.charCodeAt(i);
  }
  return array;
}

export default {
  shareViaP2P,
  shareViaQR,
  scanQRCode,
  shareViaLink,
  accessShareLink,
  shareViaClipboard
};

