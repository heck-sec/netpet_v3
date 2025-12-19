/**
 * HeckSec v3 - File Handler Module
 * Encrypts and stores files with automatic thumbnail generation
 * Supports inline storage (<200KB) and external encrypted files (>200KB)
 */

// =====================================================
//  CONSTANTS
// =====================================================

const INLINE_THRESHOLD = 200 * 1024; // 200KB
const THUMBNAIL_MAX_SIZE = 50 * 1024; // 50KB
const THUMBNAIL_DIMENSIONS = 200; // 200x200px

// =====================================================
//  FILE ENCRYPTION
// =====================================================

/**
 * Encrypt a file for storage
 * @param {File} file - File to encrypt
 * @param {CryptoKey} masterKey - Vault master key
 * @returns {object} Encrypted file data and metadata
 */
export async function encryptFile(file, masterKey) {
  try {
    // Read file as ArrayBuffer
    const fileBuffer = await file.arrayBuffer();
    const fileBytes = new Uint8Array(fileBuffer);
    
    // Generate unique IV for this file
    const iv = crypto.getRandomValues(new Uint8Array(12));
    
    // Encrypt file data
    const encrypted = await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv },
      masterKey,
      fileBytes
    );
    
    const encryptedBytes = new Uint8Array(encrypted);
    
    // Determine storage type
    const storageType = file.size < INLINE_THRESHOLD ? 'inline' : 'external';
    
    // Generate thumbnail if image
    let thumbnail = null;
    let thumbnailSize = 0;
    if (file.type.startsWith('image/')) {
      const thumbData = await generateThumbnail(file);
      if (thumbData) {
        thumbnail = await encryptThumbnail(thumbData, masterKey);
        thumbnailSize = thumbnail.length;
      }
    }
    
    return {
      fileName: file.name,
      fileType: file.type,
      fileSize: file.size,
      storageType,
      encryptedData: storageType === 'inline' ? arrayToBase64(encryptedBytes) : encryptedBytes,
      iv: Array.from(iv),
      thumbnail,
      thumbnailSize,
      hasThumbnail: thumbnail !== null
    };
  } catch (error) {
    console.error('[FileHandler] Encryption failed:', error);
    throw new Error('Failed to encrypt file');
  }
}

/**
 * Decrypt a file
 * @param {object} encryptedFile - Encrypted file data
 * @param {CryptoKey} masterKey - Vault master key
 * @returns {Blob} Decrypted file as Blob
 */
export async function decryptFile(encryptedFile, masterKey) {
  try {
    const { encryptedData, iv, fileType } = encryptedFile;
    
    // Convert data to Uint8Array
    const encryptedBytes = typeof encryptedData === 'string' 
      ? base64ToArray(encryptedData)
      : new Uint8Array(encryptedData);
    
    // Decrypt
    const decrypted = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: new Uint8Array(iv) },
      masterKey,
      encryptedBytes
    );
    
    // Return as Blob
    return new Blob([decrypted], { type: fileType });
  } catch (error) {
    console.error('[FileHandler] Decryption failed:', error);
    throw new Error('Failed to decrypt file');
  }
}

/**
 * Read external encrypted file from disk
 * @param {string} fileRef - File reference (e.g., 'hs_123.enc')
 * @returns {ArrayBuffer} Encrypted file data
 */
export async function readExternalFile(fileRef) {
  try {
    const response = await fetch(`/data/attachments/${fileRef}`);
    if (!response.ok) {
      throw new Error(`File not found: ${fileRef}`);
    }
    return await response.arrayBuffer();
  } catch (error) {
    console.error('[FileHandler] External file read failed:', error);
    throw error;
  }
}

/**
 * Write external encrypted file to disk
 * @param {string} fileRef - File reference
 * @param {Uint8Array} encryptedData - Encrypted file data
 */
export async function writeExternalFile(fileRef, encryptedData) {
  try {
    // Send to API for storage
    const formData = new FormData();
    formData.append('fileRef', fileRef);
    formData.append('data', new Blob([encryptedData]));
    
    const response = await fetch('/api/files/upload', {
      method: 'POST',
      body: formData
    });
    
    if (!response.ok) {
      throw new Error('Failed to write external file');
    }
    
    return await response.json();
  } catch (error) {
    console.error('[FileHandler] External file write failed:', error);
    throw error;
  }
}

// =====================================================
//  THUMBNAIL GENERATION
// =====================================================

/**
 * Generate thumbnail for image file
 * @param {File} imageFile - Image file
 * @returns {string} Base64 encoded thumbnail
 */
export async function generateThumbnail(imageFile) {
  try {
    // Load image
    const img = await loadImage(imageFile);
    
    // Create canvas
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    
    // Calculate dimensions (maintain aspect ratio)
    let width = img.width;
    let height = img.height;
    
    if (width > height) {
      if (width > THUMBNAIL_DIMENSIONS) {
        height = Math.round((height * THUMBNAIL_DIMENSIONS) / width);
        width = THUMBNAIL_DIMENSIONS;
      }
    } else {
      if (height > THUMBNAIL_DIMENSIONS) {
        width = Math.round((width * THUMBNAIL_DIMENSIONS) / height);
        height = THUMBNAIL_DIMENSIONS;
      }
    }
    
    canvas.width = width;
    canvas.height = height;
    
    // Draw scaled image
    ctx.drawImage(img, 0, 0, width, height);
    
    // Convert to base64 (try different quality levels to stay under limit)
    let quality = 0.8;
    let base64;
    
    do {
      base64 = canvas.toDataURL('image/jpeg', quality);
      quality -= 0.1;
    } while (base64.length > THUMBNAIL_MAX_SIZE && quality > 0.1);
    
    return base64;
  } catch (error) {
    console.error('[FileHandler] Thumbnail generation failed:', error);
    return null;
  }
}

/**
 * Encrypt thumbnail data
 */
async function encryptThumbnail(base64Data, masterKey) {
  const encoder = new TextEncoder();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  
  const encrypted = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv },
    masterKey,
    encoder.encode(base64Data)
  );
  
  return {
    iv: Array.from(iv),
    data: arrayToBase64(new Uint8Array(encrypted))
  };
}

/**
 * Decrypt thumbnail data
 */
export async function decryptThumbnail(encryptedThumb, masterKey) {
  try {
    const { iv, data } = encryptedThumb;
    const encryptedBytes = base64ToArray(data);
    
    const decrypted = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: new Uint8Array(iv) },
      masterKey,
      encryptedBytes
    );
    
    const decoder = new TextDecoder();
    return decoder.decode(decrypted);
  } catch (error) {
    console.error('[FileHandler] Thumbnail decryption failed:', error);
    return null;
  }
}

// =====================================================
//  FILE UTILITIES
// =====================================================

/**
 * Load image from File
 */
function loadImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

/**
 * Format file size for display
 */
export function formatFileSize(bytes) {
  if (bytes === 0) return '0 Bytes';
  
  const k = 1024;
  const sizes = ['Bytes', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  
  return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
}

/**
 * Get file icon based on type
 */
export function getFileIcon(fileType) {
  if (fileType.startsWith('image/')) return '🖼️';
  if (fileType.startsWith('video/')) return '🎥';
  if (fileType.startsWith('audio/')) return '🎵';
  if (fileType.includes('pdf')) return '📄';
  if (fileType.includes('zip') || fileType.includes('archive')) return '📦';
  if (fileType.includes('text')) return '📝';
  return '📎';
}

/**
 * Validate file for upload
 */
export function validateFile(file, maxSizeMB = 50) {
  const maxBytes = maxSizeMB * 1024 * 1024;
  
  if (file.size > maxBytes) {
    return {
      valid: false,
      error: `File too large (max ${maxSizeMB}MB)`
    };
  }
  
  if (file.size === 0) {
    return {
      valid: false,
      error: 'File is empty'
    };
  }
  
  return { valid: true };
}

/**
 * Download decrypted file
 */
export function downloadFile(blob, fileName) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// =====================================================
//  ENCODING UTILITIES
// =====================================================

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

// =====================================================
//  EXPORT
// =====================================================

export default {
  encryptFile,
  decryptFile,
  readExternalFile,
  writeExternalFile,
  generateThumbnail,
  decryptThumbnail,
  formatFileSize,
  getFileIcon,
  validateFile,
  downloadFile
};

