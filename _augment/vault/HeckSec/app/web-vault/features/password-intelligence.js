/**
 * HeckSec Password Intelligence System
 * 
 * Features:
 * - Password lifecycle tracking (age, last used, expiry)
 * - Intelligent password generator (wordlist, hybrid, random, leet)
 * - Strength analysis and entropy calculation
 * - Duplicate detection
 * - Common password checking
 * - Security audit dashboard
 */

// =====================================================
//  PASSWORD LIFECYCLE TRACKING
// =====================================================

/**
 * Calculate password age in days
 */
export function getPasswordAge(createdAt) {
  const created = new Date(createdAt);
  const now = new Date();
  const diffMs = now - created;
  return Math.floor(diffMs / (1000 * 60 * 60 * 24));
}

/**
 * Get risk level based on age and expiry policy
 */
export function getRiskLevel(createdAt, expiryPolicy = '90d') {
  const age = getPasswordAge(createdAt);
  const expiryDays = parseExpiryPolicy(expiryPolicy);
  
  if (expiryPolicy === 'never') return 'safe';
  if (age < expiryDays * 0.5) return 'safe';
  if (age < expiryDays) return 'warning';
  return 'danger';
}

/**
 * Parse expiry policy string to days
 */
export function parseExpiryPolicy(policy) {
  if (policy === 'never') return Infinity;
  const match = policy.match(/^(\d+)d$/);
  return match ? parseInt(match[1]) : 90;
}

/**
 * Get entries that need rotation
 */
export async function getEntriesNeedingRotation(entries) {
  return entries.filter(entry => {
    if (entry.type !== 'password' && entry.type !== 'apikey') return false;
    if (!entry.expiry_policy || entry.expiry_policy === 'never') return false;
    
    const risk = getRiskLevel(entry.created_at, entry.expiry_policy);
    return risk === 'danger';
  });
}

// =====================================================
//  PASSWORD GENERATOR
// =====================================================

const LEET_SUBSTITUTIONS = {
  'a': ['@', '4'],
  'e': ['3'],
  'i': ['1', '!'],
  'o': ['0'],
  's': ['$', '5'],
  't': ['7'],
  'l': ['1'],
  'g': ['9'],
  'b': ['8']
};

const SYMBOLS = '!@#$%^&*()_+-=[]{}|;:,.<>?';
const NUMBERS = '0123456789';
const UPPERCASE = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const LOWERCASE = 'abcdefghijklmnopqrstuvwxyz';

/**
 * Load wordlist from /data/wordlist.txt
 */
export async function loadWordlist() {
  try {
    const response = await fetch('/data/wordlist.txt');
    const text = await response.text();
    return text.split('\n').filter(w => w.trim().length > 0);
  } catch (error) {
    console.error('Failed to load wordlist:', error);
    // Fallback wordlist
    return ['correct', 'horse', 'battery', 'staple', 'dragon', 'phoenix', 'thunder', 'crystal'];
  }
}

/**
 * Apply leet speak substitutions
 */
export function applyLeetSpeak(word, intensity = 0.5) {
  let result = word;
  const chars = word.toLowerCase().split('');
  
  chars.forEach((char, index) => {
    if (LEET_SUBSTITUTIONS[char] && Math.random() < intensity) {
      const substitutions = LEET_SUBSTITUTIONS[char];
      const replacement = substitutions[Math.floor(Math.random() * substitutions.length)];
      result = result.substring(0, index) + replacement + result.substring(index + 1);
    }
  });
  
  return result;
}

/**
 * Generate password - Wordlist Mode
 */
export async function generateWordlistPassword(options = {}) {
  const {
    wordCount = 3,
    separator = '',
    capitalize = true,
    leetify = true,
    addNumbers = true,
    addSymbols = true,
    minLength = 12
  } = options;
  
  const wordlist = await loadWordlist();
  const words = [];
  
  // Pick random words
  for (let i = 0; i < wordCount; i++) {
    const word = wordlist[Math.floor(Math.random() * wordlist.length)];
    words.push(word);
  }
  
  // Join words
  let password = words.join(separator);
  
  // Apply leet speak
  if (leetify) {
    password = applyLeetSpeak(password, 0.5);
  }
  
  // Capitalize random letters
  if (capitalize) {
    const chars = password.split('');
    const numToCapitalize = Math.max(1, Math.floor(chars.length * 0.2));
    for (let i = 0; i < numToCapitalize; i++) {
      const index = Math.floor(Math.random() * chars.length);
      if (chars[index].match(/[a-z]/)) {
        chars[index] = chars[index].toUpperCase();
      }
    }
    password = chars.join('');
  }
  
  // Add numbers
  if (addNumbers) {
    const numCount = Math.floor(Math.random() * 3) + 1;
    for (let i = 0; i < numCount; i++) {
      password += NUMBERS[Math.floor(Math.random() * NUMBERS.length)];
    }
  }
  
  // Add symbols
  if (addSymbols) {
    const symbolCount = Math.floor(Math.random() * 2) + 1;
    for (let i = 0; i < symbolCount; i++) {
      password += SYMBOLS[Math.floor(Math.random() * SYMBOLS.length)];
    }
  }
  
  // Ensure minimum length
  while (password.length < minLength) {
    password += NUMBERS[Math.floor(Math.random() * NUMBERS.length)];
  }
  
  return password;
}

/**
 * Generate password - Hybrid Mode (user word + hardening)
 */
export function generateHybridPassword(userWord, options = {}) {
  const {
    capitalize = true,
    leetify = true,
    addNumbers = true,
    addSymbols = true,
    minLength = 12
  } = options;
  
  let password = userWord;
  
  // Apply leet speak
  if (leetify) {
    password = applyLeetSpeak(password, 0.7);
  }
  
  // Capitalize first letter
  if (capitalize && password.length > 0) {
    password = password[0].toUpperCase() + password.slice(1);
  }
  
  // Add random numbers
  if (addNumbers) {
    const numCount = Math.floor(Math.random() * 4) + 2;
    for (let i = 0; i < numCount; i++) {
      password += NUMBERS[Math.floor(Math.random() * NUMBERS.length)];
    }
  }
  
  // Add symbols
  if (addSymbols) {
    const symbolCount = Math.floor(Math.random() * 3) + 1;
    for (let i = 0; i < symbolCount; i++) {
      password += SYMBOLS[Math.floor(Math.random() * SYMBOLS.length)];
    }
  }
  
  // Ensure minimum length
  while (password.length < minLength) {
    const charset = UPPERCASE + LOWERCASE + NUMBERS + SYMBOLS;
    password += charset[Math.floor(Math.random() * charset.length)];
  }
  
  return password;
}

/**
 * Generate password - Random Mode (cryptographically secure)
 */
export function generateRandomPassword(options = {}) {
  const {
    length = 16,
    includeUppercase = true,
    includeLowercase = true,
    includeNumbers = true,
    includeSymbols = true
  } = options;
  
  let charset = '';
  if (includeUppercase) charset += UPPERCASE;
  if (includeLowercase) charset += LOWERCASE;
  if (includeNumbers) charset += NUMBERS;
  if (includeSymbols) charset += SYMBOLS;
  
  if (charset.length === 0) {
    charset = UPPERCASE + LOWERCASE + NUMBERS + SYMBOLS;
  }
  
  // Use crypto.getRandomValues for secure randomness
  const array = new Uint32Array(length);
  crypto.getRandomValues(array);
  
  let password = '';
  for (let i = 0; i < length; i++) {
    password += charset[array[i] % charset.length];
  }
  
  // Ensure at least one of each required type
  if (includeUppercase && !password.match(/[A-Z]/)) {
    password = password.substring(0, length - 1) + UPPERCASE[Math.floor(Math.random() * UPPERCASE.length)];
  }
  if (includeLowercase && !password.match(/[a-z]/)) {
    password = password.substring(0, length - 1) + LOWERCASE[Math.floor(Math.random() * LOWERCASE.length)];
  }
  if (includeNumbers && !password.match(/[0-9]/)) {
    password = password.substring(0, length - 1) + NUMBERS[Math.floor(Math.random() * NUMBERS.length)];
  }
  if (includeSymbols && !password.match(/[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]/)) {
    password = password.substring(0, length - 1) + SYMBOLS[Math.floor(Math.random() * SYMBOLS.length)];
  }
  
  return password;
}

/**
 * Save generator settings
 */
export async function saveGeneratorSettings(settings) {
  try {
    await fetch('/api/generator-settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings)
    });
  } catch (error) {
    console.error('Failed to save generator settings:', error);
  }
}

/**
 * Load generator settings
 */
export async function loadGeneratorSettings() {
  try {
    const response = await fetch('/api/generator-settings');
    return await response.json();
  } catch (error) {
    console.error('Failed to load generator settings:', error);
    return {
      mode: 'wordlist',
      wordCount: 3,
      length: 16,
      capitalize: true,
      leetify: true,
      includeUppercase: true,
      includeLowercase: true,
      includeNumbers: true,
      includeSymbols: true
    };
  }
}

// =====================================================
//  PASSWORD STRENGTH ANALYSIS
// =====================================================

/**
 * Calculate password entropy (bits)
 */
export function calculateEntropy(password) {
  let charsetSize = 0;
  
  if (password.match(/[a-z]/)) charsetSize += 26;
  if (password.match(/[A-Z]/)) charsetSize += 26;
  if (password.match(/[0-9]/)) charsetSize += 10;
  if (password.match(/[^a-zA-Z0-9]/)) charsetSize += 32;
  
  return Math.log2(Math.pow(charsetSize, password.length));
}

/**
 * Analyze password strength
 */
export async function analyzePasswordStrength(password) {
  const entropy = calculateEntropy(password);
  const length = password.length;
  
  // Check against common passwords
  const isCommon = await checkCommonPassword(password);
  
  // Check for patterns
  const hasSequential = /(?:abc|bcd|cde|def|efg|fgh|ghi|hij|ijk|jkl|klm|lmn|mno|nop|opq|pqr|qrs|rst|stu|tuv|uvw|vwx|wxy|xyz|012|123|234|345|456|567|678|789)/i.test(password);
  const hasRepeating = /(.)\1{2,}/.test(password);
  
  // Calculate score
  let score = 0;
  if (length >= 12) score += 20;
  if (length >= 16) score += 10;
  if (entropy >= 60) score += 30;
  if (entropy >= 80) score += 20;
  if (password.match(/[a-z]/)) score += 5;
  if (password.match(/[A-Z]/)) score += 5;
  if (password.match(/[0-9]/)) score += 5;
  if (password.match(/[^a-zA-Z0-9]/)) score += 5;
  
  if (isCommon) score -= 50;
  if (hasSequential) score -= 10;
  if (hasRepeating) score -= 10;
  
  score = Math.max(0, Math.min(100, score));
  
  return {
    score,
    entropy: Math.round(entropy),
    length,
    isCommon,
    hasSequential,
    hasRepeating,
    strength: score >= 80 ? 'strong' : score >= 50 ? 'medium' : 'weak'
  };
}

/**
 * Check if password is in common passwords list
 */
export async function checkCommonPassword(password) {
  try {
    const response = await fetch('/data/common-passwords.txt');
    const text = await response.text();
    const commonPasswords = text.split('\n').map(p => p.trim().toLowerCase());
    return commonPasswords.includes(password.toLowerCase());
  } catch (error) {
    console.error('Failed to load common passwords:', error);
    return false;
  }
}

// =====================================================
//  DUPLICATE DETECTION
// =====================================================

/**
 * Find duplicate passwords in vault
 */
export function findDuplicates(entries) {
  const passwordMap = new Map();
  const duplicates = [];
  
  entries.forEach(entry => {
    if (entry.type === 'password' && entry.value) {
      if (passwordMap.has(entry.value)) {
        passwordMap.get(entry.value).push(entry);
      } else {
        passwordMap.set(entry.value, [entry]);
      }
    }
  });
  
  passwordMap.forEach((entries, password) => {
    if (entries.length > 1) {
      duplicates.push({ password, entries });
    }
  });
  
  return duplicates;
}

/**
 * Find similar passwords (same stem)
 */
export function findSimilarPasswords(entries) {
  const similar = [];
  
  for (let i = 0; i < entries.length; i++) {
    for (let j = i + 1; j < entries.length; j++) {
      const entry1 = entries[i];
      const entry2 = entries[j];
      
      if (entry1.type !== 'password' || entry2.type !== 'password') continue;
      if (!entry1.value || !entry2.value) continue;
      
      const similarity = calculateSimilarity(entry1.value, entry2.value);
      if (similarity > 0.7) {
        similar.push({ entry1, entry2, similarity });
      }
    }
  }
  
  return similar;
}

/**
 * Calculate similarity between two strings (0-1)
 */
function calculateSimilarity(str1, str2) {
  const longer = str1.length > str2.length ? str1 : str2;
  const shorter = str1.length > str2.length ? str2 : str1;
  
  if (longer.length === 0) return 1.0;
  
  const editDistance = levenshteinDistance(longer, shorter);
  return (longer.length - editDistance) / longer.length;
}

/**
 * Calculate Levenshtein distance
 */
function levenshteinDistance(str1, str2) {
  const matrix = [];
  
  for (let i = 0; i <= str2.length; i++) {
    matrix[i] = [i];
  }
  
  for (let j = 0; j <= str1.length; j++) {
    matrix[0][j] = j;
  }
  
  for (let i = 1; i <= str2.length; i++) {
    for (let j = 1; j <= str1.length; j++) {
      if (str2.charAt(i - 1) === str1.charAt(j - 1)) {
        matrix[i][j] = matrix[i - 1][j - 1];
      } else {
        matrix[i][j] = Math.min(
          matrix[i - 1][j - 1] + 1,
          matrix[i][j - 1] + 1,
          matrix[i - 1][j] + 1
        );
      }
    }
  }
  
  return matrix[str2.length][str1.length];
}

export default {
  getPasswordAge,
  getRiskLevel,
  getEntriesNeedingRotation,
  generateWordlistPassword,
  generateHybridPassword,
  generateRandomPassword,
  analyzePasswordStrength,
  findDuplicates,
  findSimilarPasswords
};

