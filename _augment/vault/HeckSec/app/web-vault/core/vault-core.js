/**
 * HeckSec v3.8 - Vault Core
 * Modern vault encryption/decryption with File System Access API
 */

export class VaultCore {
  constructor() {
    this.masterKey = null;
  }

  async unlockWithFileHandle(password, fileHandle) {
    try {
      const file = await fileHandle.getFile();
      const content = await file.text();
      const vaultData = JSON.parse(content);

      // Check if vault has salt
      if (!vaultData.salt) {
        return { success: false, error: 'Vault needs initialization - no salt found' };
      }

      // Derive master key using the same method as v2
      const salt = new Uint8Array(vaultData.salt);
      const masterKey = await this.deriveKeyV2Compatible(password, salt);
      
      // v1.0/3.8 format: vault is plaintext, only entries are encrypted
      if (vaultData.version === "1.0" || vaultData.version === "3.8") {
        // Verify password by trying to decrypt first entry (if exists)
        if (vaultData.entries && vaultData.entries.length > 0) {
          const firstEntry = vaultData.entries[0];
          if (firstEntry.encrypted) {
            try {
              // Try to decrypt first entry to verify password
              await this.decryptV2Compatible(
                firstEntry.encrypted,
                masterKey,
                firstEntry.origin || ''
              );
            } catch (decryptError) {
              return { success: false, error: 'Invalid password' };
            }
          }
        }
        
        return {
          success: true,
          masterKey: masterKey,
          vaultData: vaultData
        };
      }

      // v3 encrypted vault format (whole vault is encrypted)
      const decryptedData = await this.decrypt(
        new Uint8Array(vaultData.data),
        new Uint8Array(vaultData.iv),
        masterKey
      );

      const vaultContents = JSON.parse(new TextDecoder().decode(decryptedData));

      return {
        success: true,
        masterKey: masterKey,
        vaultData: vaultContents
      };

    } catch (error) {
      console.error('Unlock error:', error);
      return { success: false, error: 'Invalid password or corrupted vault' };
    }
  }

  // v2-compatible key derivation
  async deriveKeyV2Compatible(password, salt) {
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

  // v2-compatible decryption
  async decryptV2Compatible(encryptedData, key, additionalData = '') {
    const decoder = new TextDecoder();
    
    const iv = new Uint8Array(encryptedData.iv);
    const data = new Uint8Array(encryptedData.data);
    
    const decrypted = await crypto.subtle.decrypt(
      {
        name: 'AES-GCM',
        iv: iv,
        additionalData: new TextEncoder().encode(additionalData)
      },
      key,
      data
    );
    
    return decoder.decode(decrypted);
  }

  async unlock(password, vaultPath) {
    // For now, redirect to file picker since we're using File System Access API
    throw new Error('Please use the file picker to select your vault file');
  }

  async initializeVault(password, fileHandle) {
    try {
      // Generate salt and IV
      const salt = crypto.getRandomValues(new Uint8Array(32));
      const iv = crypto.getRandomValues(new Uint8Array(12));

      // Derive master key
      const masterKey = await this.deriveKey(password, salt);

      // Create initial vault structure
      const initialVault = {
        version: "3.8",
        created: new Date().toISOString(),
        entries: [],
        categories: ["Login", "Note", "TOTP", "File", "SSH Key", "API Key"],
        settings: {
          autoLock: 600,
          theme: "default"
        }
      };

      // Encrypt vault data
      const encryptedData = await this.encrypt(
        new TextEncoder().encode(JSON.stringify(initialVault)),
        iv,
        masterKey
      );

      // Create vault file structure
      const vaultFile = {
        version: "3.8",
        salt: Array.from(salt),
        iv: Array.from(iv),
        data: Array.from(encryptedData)
      };

      // Write to file
      const writable = await fileHandle.createWritable();
      await writable.write(JSON.stringify(vaultFile, null, 2));
      await writable.close();

      return {
        success: true,
        masterKey: masterKey,
        vaultData: initialVault
      };

    } catch (error) {
      console.error('Initialize error:', error);
      return { success: false, error: error.message };
    }
  }

  async deriveKey(password, salt) {
    const encoder = new TextEncoder();
    const passwordBuffer = encoder.encode(password);

    const keyMaterial = await crypto.subtle.importKey(
      'raw',
      passwordBuffer,
      { name: 'PBKDF2' },
      false,
      ['deriveKey']
    );

    return await crypto.subtle.deriveKey(
      {
        name: 'PBKDF2',
        salt: salt,
        iterations: 600000,
        hash: 'SHA-256'
      },
      keyMaterial,
      { name: 'AES-GCM', length: 256 },
      false,
      ['encrypt', 'decrypt']
    );
  }

  async encrypt(data, iv, key) {
    return await crypto.subtle.encrypt(
      { name: 'AES-GCM', iv: iv },
      key,
      data
    );
  }

  async decrypt(encryptedData, iv, key) {
    return await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: iv },
      key,
      encryptedData
    );
  }
}