/**
 * HeckSec CSV Import Module
 * Imports passwords from Google, Chrome, Bitwarden, 1Password, LastPass
 */

// Detect CSV format based on headers
export function detectCSVFormat(headers) {
  const h = headers.map(s => s.toLowerCase().trim());
  
  // Google Passwords: name, url, username, password, note
  if (h.includes('name') && h.includes('url') && h.includes('username') && h.includes('password')) {
    return 'google';
  }
  // Bitwarden: name, login_uri, login_username, login_password, notes
  if (h.includes('login_uri') || h.includes('login_username')) {
    return 'bitwarden';
  }
  // 1Password: Title, Website, Username, Password
  if (h.includes('title') && h.includes('website')) {
    return '1password';
  }
  // LastPass: url, username, password, extra, name, grouping
  if (h.includes('grouping') && h.includes('extra')) {
    return 'lastpass';
  }
  // Chrome: name, url, username, password (same as Google)
  return 'generic';
}

// Parse CSV string to array of objects
export function parseCSV(csvText) {
  const lines = csvText.split(/\r?\n/).filter(l => l.trim());
  if (lines.length < 2) return { headers: [], rows: [] };
  
  // Parse header - handle quoted values
  const headers = parseCSVLine(lines[0]);
  const rows = [];
  
  for (let i = 1; i < lines.length; i++) {
    const values = parseCSVLine(lines[i]);
    if (values.length === headers.length) {
      const row = {};
      headers.forEach((h, idx) => {
        row[h.toLowerCase().trim()] = values[idx] || '';
      });
      rows.push(row);
    }
  }
  
  return { headers, rows };
}

// Parse a single CSV line (handles quoted values with commas)
function parseCSVLine(line) {
  const result = [];
  let current = '';
  let inQuotes = false;
  
  for (let i = 0; i < line.length; i++) {
    const char = line[i];
    const nextChar = line[i + 1];
    
    if (char === '"' && !inQuotes) {
      inQuotes = true;
    } else if (char === '"' && inQuotes) {
      if (nextChar === '"') {
        current += '"';
        i++; // Skip escaped quote
      } else {
        inQuotes = false;
      }
    } else if (char === ',' && !inQuotes) {
      result.push(current.trim());
      current = '';
    } else {
      current += char;
    }
  }
  result.push(current.trim());
  return result;
}

// Normalize row to HeckSec entry format based on source
export function normalizeEntry(row, format) {
  const entry = {
    type: 'password',
    label: '',
    origin: '',
    username: '',
    password: '',
    notes: '',
    importSource: format,
    importedAt: new Date().toISOString()
  };
  
  switch (format) {
    case 'google':
    case 'generic':
      entry.label = row.name || extractDomain(row.url) || 'Imported';
      entry.origin = row.url || '';
      entry.username = row.username || '';
      entry.password = row.password || '';
      entry.notes = row.note || row.notes || '';
      break;
      
    case 'bitwarden':
      entry.label = row.name || extractDomain(row.login_uri) || 'Imported';
      entry.origin = row.login_uri || '';
      entry.username = row.login_username || '';
      entry.password = row.login_password || '';
      entry.notes = row.notes || '';
      break;
      
    case '1password':
      entry.label = row.title || extractDomain(row.website) || 'Imported';
      entry.origin = row.website || row.url || '';
      entry.username = row.username || '';
      entry.password = row.password || '';
      entry.notes = row.notes || '';
      break;
      
    case 'lastpass':
      entry.label = row.name || extractDomain(row.url) || 'Imported';
      entry.origin = row.url || '';
      entry.username = row.username || '';
      entry.password = row.password || '';
      entry.notes = row.extra || '';
      entry.folder = row.grouping || '';
      break;
  }
  
  return entry;
}

// Extract domain from URL for label fallback
function extractDomain(url) {
  if (!url) return '';
  try {
    const u = new URL(url);
    return u.hostname.replace('www.', '');
  } catch {
    return url.split('/')[2] || url;
  }
}

// Find duplicates based on origin + username
export function findImportDuplicates(newEntries, existingEntries) {
  const existing = new Map();
  existingEntries.forEach(e => {
    const key = `${e.origin?.toLowerCase()}:${e.username?.toLowerCase()}`;
    if (!existing.has(key)) existing.set(key, []);
    existing.get(key).push(e);
  });
  
  return newEntries.map(entry => {
    const key = `${entry.origin?.toLowerCase()}:${entry.username?.toLowerCase()}`;
    const matches = existing.get(key) || [];
    return { entry, duplicates: matches, isDuplicate: matches.length > 0 };
  });
}

