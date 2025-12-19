/**
 * HeckSec v3 - Smart Fill Module
 * Intelligent form filling with multi-account support and context awareness
 * Detects which credentials to use based on domain, username, and page context
 */

// =====================================================
//  SMART MATCHING
// =====================================================

/**
 * Find best matching entry for current page
 * @param {array} entries - All vault entries
 * @param {object} context - Page context (domain, username, title, path)
 * @returns {object} Best match with confidence score
 */
export function findBestMatch(entries, context) {
  const {
    domain,
    username = '',
    title = '',
    path = ''
  } = context;
  
  // Score each entry
  const scored = entries
    .filter(entry => entry.type === 'password')
    .map(entry => ({
      entry,
      score: calculateMatchScore(entry, context)
    }))
    .sort((a, b) => b.score - a.score);
  
  if (scored.length === 0) {
    return { match: null, confidence: 0, alternatives: [] };
  }
  
  const best = scored[0];
  const alternatives = scored.slice(1, 4); // Top 3 alternatives
  
  return {
    match: best.entry,
    confidence: best.score,
    alternatives: alternatives.map(s => s.entry),
    shouldPrompt: best.score < 150 || (scored.length > 1 && scored[1].score > 100)
  };
}

/**
 * Calculate match score for an entry
 */
function calculateMatchScore(entry, context) {
  let score = 0;
  
  // Domain match (highest priority)
  if (entry.origin && context.domain) {
    const entryDomain = extractDomain(entry.origin);
    const contextDomain = context.domain;
    
    if (entryDomain === contextDomain) {
      score += 100; // Exact domain match
    } else if (entryDomain.includes(contextDomain) || contextDomain.includes(entryDomain)) {
      score += 50; // Partial domain match
    }
  }
  
  // Username match
  if (entry.username && context.username) {
    if (entry.username.toLowerCase() === context.username.toLowerCase()) {
      score += 50; // Exact username match
    } else if (entry.username.toLowerCase().includes(context.username.toLowerCase())) {
      score += 25; // Partial username match
    }
  }
  
  // Page title match
  if (entry.label && context.title) {
    const labelLower = entry.label.toLowerCase();
    const titleLower = context.title.toLowerCase();
    
    if (titleLower.includes(labelLower) || labelLower.includes(titleLower)) {
      score += 25;
    }
  }
  
  // URL path match
  if (entry.origin && context.path) {
    const entryPath = new URL(entry.origin).pathname;
    if (entryPath === context.path) {
      score += 10;
    }
  }
  
  // Recency bonus (recently used entries get slight boost)
  if (entry.lastUsed) {
    const daysSinceUse = (Date.now() - new Date(entry.lastUsed).getTime()) / (1000 * 60 * 60 * 24);
    if (daysSinceUse < 7) {
      score += 5;
    }
  }
  
  return score;
}

/**
 * Extract domain from URL
 */
function extractDomain(url) {
  try {
    const urlObj = new URL(url.startsWith('http') ? url : `https://${url}`);
    return urlObj.hostname.replace('www.', '');
  } catch {
    return url.replace('www.', '');
  }
}

// =====================================================
//  FORM DETECTION
// =====================================================

/**
 * Detect login form on page
 * @returns {object} Form fields and metadata
 */
export function detectLoginForm() {
  const forms = document.querySelectorAll('form');
  let bestForm = null;
  let bestScore = 0;
  
  forms.forEach(form => {
    const score = scoreLoginForm(form);
    if (score > bestScore) {
      bestScore = score;
      bestForm = form;
    }
  });
  
  if (!bestForm) {
    // Try to find fields outside forms
    return detectStandaloneFields();
  }
  
  return analyzeForm(bestForm);
}

/**
 * Score form as potential login form
 */
function scoreLoginForm(form) {
  let score = 0;
  
  const inputs = form.querySelectorAll('input');
  let hasPassword = false;
  let hasUsername = false;
  
  inputs.forEach(input => {
    const type = input.type.toLowerCase();
    const name = (input.name || '').toLowerCase();
    const id = (input.id || '').toLowerCase();
    
    if (type === 'password') {
      hasPassword = true;
      score += 50;
    }
    
    if (type === 'email' || 
        name.includes('email') || name.includes('user') || name.includes('login') ||
        id.includes('email') || id.includes('user') || id.includes('login')) {
      hasUsername = true;
      score += 30;
    }
  });
  
  // Must have both username and password
  if (hasPassword && hasUsername) {
    score += 20;
  } else {
    score = 0;
  }
  
  // Check for submit button
  const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
  if (submitBtn) {
    const btnText = (submitBtn.textContent || submitBtn.value || '').toLowerCase();
    if (btnText.includes('sign in') || btnText.includes('log in') || btnText.includes('login')) {
      score += 10;
    }
  }
  
  return score;
}

/**
 * Analyze form and extract fields
 */
function analyzeForm(form) {
  const inputs = form.querySelectorAll('input');
  let usernameField = null;
  let passwordField = null;
  let emailField = null;
  
  inputs.forEach(input => {
    const type = input.type.toLowerCase();
    const name = (input.name || '').toLowerCase();
    const id = (input.id || '').toLowerCase();
    
    if (type === 'password' && !passwordField) {
      passwordField = input;
    }
    
    if (type === 'email' && !emailField) {
      emailField = input;
    }
    
    if (!usernameField && (
      type === 'text' && (
        name.includes('user') || name.includes('login') ||
        id.includes('user') || id.includes('login')
      )
    )) {
      usernameField = input;
    }
  });
  
  return {
    form,
    usernameField: usernameField || emailField,
    passwordField,
    currentUsername: (usernameField || emailField)?.value || '',
    isLoginForm: !!(usernameField || emailField) && !!passwordField
  };
}

/**
 * Detect standalone fields (not in form)
 */
function detectStandaloneFields() {
  const allInputs = document.querySelectorAll('input');
  let usernameField = null;
  let passwordField = null;
  
  allInputs.forEach(input => {
    const type = input.type.toLowerCase();
    const name = (input.name || '').toLowerCase();
    const id = (input.id || '').toLowerCase();
    
    if (type === 'password' && !passwordField) {
      passwordField = input;
    }
    
    if ((type === 'email' || type === 'text') && !usernameField) {
      if (name.includes('user') || name.includes('email') || name.includes('login') ||
          id.includes('user') || id.includes('email') || id.includes('login')) {
        usernameField = input;
      }
    }
  });
  
  return {
    form: null,
    usernameField,
    passwordField,
    currentUsername: usernameField?.value || '',
    isLoginForm: !!usernameField && !!passwordField
  };
}

// =====================================================
//  FORM FILLING
// =====================================================

/**
 * Fill credentials into form
 * @param {object} credentials - Username and password
 * @param {object} formData - Form fields from detectLoginForm()
 */
export function fillCredentials(credentials, formData) {
  const { username, password } = credentials;
  const { usernameField, passwordField } = formData;
  
  if (usernameField && username) {
    usernameField.value = username;
    triggerInputEvents(usernameField);
  }
  
  if (passwordField && password) {
    passwordField.value = password;
    triggerInputEvents(passwordField);
  }
  
  return {
    success: true,
    filledUsername: !!usernameField,
    filledPassword: !!passwordField
  };
}

/**
 * Trigger input events for React/Vue compatibility
 */
function triggerInputEvents(element) {
  element.dispatchEvent(new Event('input', { bubbles: true }));
  element.dispatchEvent(new Event('change', { bubbles: true }));
  element.dispatchEvent(new Event('blur', { bubbles: true }));
}

// =====================================================
//  SAVE DETECTION
// =====================================================

/**
 * Monitor form for credential save opportunities
 * @param {function} onSave - Callback when credentials should be saved
 * @returns {object} Monitor control object
 */
export function monitorForSave(onSave) {
  const formData = detectLoginForm();
  
  if (!formData.isLoginForm) {
    return { stop: () => {} };
  }
  
  const { form, usernameField, passwordField } = formData;
  
  // Monitor form submit
  const submitHandler = (e) => {
    const username = usernameField?.value || '';
    const password = passwordField?.value || '';
    
    if (username && password) {
      // Delay to allow form submission
      setTimeout(() => {
        onSave({
          username,
          password,
          origin: window.location.hostname,
          url: window.location.href,
          title: document.title
        });
      }, 100);
    }
  };
  
  if (form) {
    form.addEventListener('submit', submitHandler);
  }
  
  // Monitor beforeunload as backup
  const unloadHandler = () => {
    const username = usernameField?.value || '';
    const password = passwordField?.value || '';
    
    if (username && password && password !== formData.currentPassword) {
      onSave({
        username,
        password,
        origin: window.location.hostname,
        url: window.location.href,
        title: document.title
      });
    }
  };
  
  window.addEventListener('beforeunload', unloadHandler);
  
  return {
    stop: () => {
      if (form) {
        form.removeEventListener('submit', submitHandler);
      }
      window.removeEventListener('beforeunload', unloadHandler);
    }
  };
}

// =====================================================
//  CONTEXT EXTRACTION
// =====================================================

/**
 * Extract page context for matching
 */
export function extractPageContext() {
  return {
    domain: window.location.hostname.replace('www.', ''),
    path: window.location.pathname,
    title: document.title,
    url: window.location.href,
    username: detectLoginForm().currentUsername
  };
}

// =====================================================
//  EXPORT
// =====================================================

export default {
  findBestMatch,
  detectLoginForm,
  fillCredentials,
  monitorForSave,
  extractPageContext
};

