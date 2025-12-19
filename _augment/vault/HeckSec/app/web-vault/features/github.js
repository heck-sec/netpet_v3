/**
 * HeckSec v3.6 - GitHub Integration
 * 
 * Features:
 * - Repository management and tracking
 * - Issue and PR synchronization
 * - Commit history monitoring
 * - Project dashboard
 * - Automated workflows
 * - Blockie avatars for projects
 * 
 * Security:
 * - GitHub Personal Access Tokens (PAT) encrypted in vault
 * - Users provide their own tokens (no hardcoded keys)
 * - Fine-grained permissions support
 * - Token expiry tracking
 * 
 * @module features/github
 */

// ============================================================================
// Constants
// ============================================================================

const GITHUB_API_BASE = 'https://api.github.com';
const GITHUB_API_VERSION = '2022-11-28';

// ============================================================================
// Project Management
// ============================================================================

/**
 * Create GitHub project entry
 * @param {object} projectData - Project configuration
 * @returns {Promise<object>} Project entry
 */
export async function createGitHubProject(projectData) {
  const {
    label,
    repoOwner,
    repoName,
    personalAccessToken,
    autoSync = true
  } = projectData;
  
  // Validate token and fetch repo info
  const repoInfo = await fetchRepositoryInfo(repoOwner, repoName, personalAccessToken);
  
  if (!repoInfo) {
    throw new Error('Failed to fetch repository info. Check token permissions.');
  }
  
  // Generate blockie seed from repo URL
  const repoUrl = `https://github.com/${repoOwner}/${repoName}`;
  const blockieSeed = repoUrl;
  
  const entry = {
    id: `hs_github_${repoOwner}_${repoName}_${Date.now()}`,
    type: 'github_project',
    label: label || `${repoOwner}/${repoName}`,
    encrypted: {
      iv: null,
      data: { personalAccessToken }  // Will be encrypted
    },
    metadata: {
      repo_owner: repoOwner,
      repo_name: repoName,
      repo_url: repoUrl,
      default_branch: repoInfo.default_branch,
      visibility: repoInfo.visibility,
      topics: repoInfo.topics || [],
      description: repoInfo.description,
      language: repoInfo.language,
      auto_sync: autoSync,
      last_synced: null,
      blockie_seed: blockieSeed,
      stats: {
        stars: repoInfo.stargazers_count,
        forks: repoInfo.forks_count,
        open_issues: repoInfo.open_issues_count,
        watchers: repoInfo.watchers_count
      },
      created_at: new Date().toISOString()
    }
  };
  
  return entry;
}

/**
 * Fetch repository information from GitHub API
 * @param {string} owner - Repository owner
 * @param {string} repo - Repository name
 * @param {string} token - GitHub PAT
 * @returns {Promise<object>} Repository data
 */
export async function fetchRepositoryInfo(owner, repo, token) {
  try {
    const response = await fetch(`${GITHUB_API_BASE}/repos/${owner}/${repo}`, {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION
      }
    });
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('[GitHub] Failed to fetch repository:', error);
    return null;
  }
}

// ============================================================================
// Issue Management
// ============================================================================

/**
 * Sync issues from GitHub
 * @param {object} project - GitHub project entry
 * @param {string} token - Decrypted PAT
 * @param {object} options - Sync options
 * @returns {Promise<array>} Issues
 */
export async function syncIssues(project, token, options = {}) {
  const {
    state = 'all',  // 'open', 'closed', 'all'
    labels = null,
    since = null,
    limit = 100
  } = options;
  
  const { repo_owner, repo_name } = project.metadata;
  
  try {
    let url = `${GITHUB_API_BASE}/repos/${repo_owner}/${repo_name}/issues?state=${state}&per_page=${limit}`;
    
    if (labels) {
      url += `&labels=${labels}`;
    }
    
    if (since) {
      url += `&since=${since}`;
    }
    
    const response = await fetch(url, {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION
      }
    });
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    const issues = await response.json();
    
    // Filter out pull requests (they appear in issues endpoint)
    return issues.filter(issue => !issue.pull_request);
  } catch (error) {
    console.error('[GitHub] Failed to sync issues:', error);
    return [];
  }
}

/**
 * Create new issue
 * @param {object} project - GitHub project entry
 * @param {string} token - Decrypted PAT
 * @param {object} issueData - Issue data
 * @returns {Promise<object>} Created issue
 */
export async function createIssue(project, token, issueData) {
  const { repo_owner, repo_name } = project.metadata;
  const { title, body, labels = [], assignees = [] } = issueData;
  
  try {
    const response = await fetch(`${GITHUB_API_BASE}/repos/${repo_owner}/${repo_name}/issues`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        title,
        body,
        labels,
        assignees
      })
    });
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('[GitHub] Failed to create issue:', error);
    throw error;
  }
}

// ============================================================================
// Pull Request Management
// ============================================================================

/**
 * Sync pull requests from GitHub
 * @param {object} project - GitHub project entry
 * @param {string} token - Decrypted PAT
 * @param {object} options - Sync options
 * @returns {Promise<array>} Pull requests
 */
export async function syncPullRequests(project, token, options = {}) {
  const {
    state = 'open',  // 'open', 'closed', 'all'
    limit = 100
  } = options;
  
  const { repo_owner, repo_name } = project.metadata;
  
  try {
    const response = await fetch(
      `${GITHUB_API_BASE}/repos/${repo_owner}/${repo_name}/pulls?state=${state}&per_page=${limit}`,
      {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Accept': 'application/vnd.github+json',
          'X-GitHub-Api-Version': GITHUB_API_VERSION
        }
      }
    );
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('[GitHub] Failed to sync pull requests:', error);
    return [];
  }
}

// ============================================================================
// Commit History
// ============================================================================

/**
 * Sync commits from GitHub
 * @param {object} project - GitHub project entry
 * @param {string} token - Decrypted PAT
 * @param {object} options - Sync options
 * @returns {Promise<array>} Commits
 */
export async function syncCommits(project, token, options = {}) {
  const {
    branch = null,
    since = null,
    until = null,
    limit = 100
  } = options;
  
  const { repo_owner, repo_name, default_branch } = project.metadata;
  const targetBranch = branch || default_branch;
  
  try {
    let url = `${GITHUB_API_BASE}/repos/${repo_owner}/${repo_name}/commits?sha=${targetBranch}&per_page=${limit}`;
    
    if (since) {
      url += `&since=${since}`;
    }
    
    if (until) {
      url += `&until=${until}`;
    }
    
    const response = await fetch(url, {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION
      }
    });
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('[GitHub] Failed to sync commits:', error);
    return [];
  }
}

// ============================================================================
// Project Sync
// ============================================================================

/**
 * Full project sync (issues, PRs, commits)
 * @param {object} project - GitHub project entry
 * @param {string} token - Decrypted PAT
 * @returns {Promise<object>} Sync results
 */
export async function syncProject(project, token) {
  console.log(`[GitHub] Syncing project: ${project.metadata.repo_owner}/${project.metadata.repo_name}`);
  
  const results = {
    issues: [],
    pullRequests: [],
    commits: [],
    stats: {},
    errors: []
  };
  
  try {
    // Sync issues
    results.issues = await syncIssues(project, token, { state: 'all', limit: 50 });
    
    // Sync pull requests
    results.pullRequests = await syncPullRequests(project, token, { state: 'all', limit: 50 });
    
    // Sync recent commits
    const since = new Date(Date.now() - 30 * 24 * 60 * 60 * 1000).toISOString();  // Last 30 days
    results.commits = await syncCommits(project, token, { since, limit: 100 });
    
    // Update stats
    results.stats = {
      open_issues: results.issues.filter(i => i.state === 'open').length,
      closed_issues: results.issues.filter(i => i.state === 'closed').length,
      open_prs: results.pullRequests.filter(pr => pr.state === 'open').length,
      merged_prs: results.pullRequests.filter(pr => pr.merged_at).length,
      recent_commits: results.commits.length
    };
    
    console.log(`[GitHub] Sync complete:`, results.stats);
    
    return results;
  } catch (error) {
    console.error('[GitHub] Sync failed:', error);
    results.errors.push(error.message);
    return results;
  }
}

// ============================================================================
// Blockie Avatar Integration
// ============================================================================

/**
 * Generate blockie avatar for GitHub project
 * @param {object} project - GitHub project entry
 * @param {object} options - Blockie options
 * @returns {HTMLCanvasElement} Blockie canvas
 */
export function generateProjectBlockie(project, options = {}) {
  const seed = project.metadata.blockie_seed || project.metadata.repo_url;
  
  if (typeof window !== 'undefined' && window.blockies) {
    return window.blockies.create({
      seed,
      size: options.size || 8,
      scale: options.scale || 4,
      color: options.color,
      bgcolor: options.bgcolor,
      spotcolor: options.spotcolor
    });
  }
  
  throw new Error('Blockie library not loaded');
}

/**
 * Display project with blockie in UI
 * @param {object} project - GitHub project entry
 * @param {HTMLElement} container - Container element
 */
export function displayProjectWithBlockie(project, container) {
  const canvas = generateProjectBlockie(project);
  canvas.classList.add('project-blockie');
  
  const projectDiv = document.createElement('div');
  projectDiv.classList.add('github-project-item');
  
  const avatarDiv = document.createElement('div');
  avatarDiv.classList.add('project-avatar');
  avatarDiv.appendChild(canvas);
  
  const detailsDiv = document.createElement('div');
  detailsDiv.classList.add('project-details');
  detailsDiv.innerHTML = `
    <h3>🐙 ${project.label}</h3>
    <p class="project-url">${project.metadata.repo_owner}/${project.metadata.repo_name}</p>
    <p class="project-stats">
      ⭐ ${project.metadata.stats.stars} | 
      🍴 ${project.metadata.stats.forks} | 
      📝 ${project.metadata.stats.open_issues} issues
    </p>
  `;
  
  projectDiv.appendChild(avatarDiv);
  projectDiv.appendChild(detailsDiv);
  container.appendChild(projectDiv);
}

// ============================================================================
// Utility Functions
// ============================================================================

/**
 * Validate GitHub Personal Access Token
 */
export async function validateToken(token) {
  try {
    const response = await fetch(`${GITHUB_API_BASE}/user`, {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION
      }
    });
    
    return response.ok;
  } catch (error) {
    return false;
  }
}

/**
 * Get authenticated user info
 */
export async function getAuthenticatedUser(token) {
  try {
    const response = await fetch(`${GITHUB_API_BASE}/user`, {
      headers: {
        'Authorization': `Bearer ${token}`,
        'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': GITHUB_API_VERSION
      }
    });
    
    if (!response.ok) {
      throw new Error(`GitHub API error: ${response.status}`);
    }
    
    return await response.json();
  } catch (error) {
    console.error('[GitHub] Failed to get user info:', error);
    return null;
  }
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  createGitHubProject,
  fetchRepositoryInfo,
  syncIssues,
  createIssue,
  syncPullRequests,
  syncCommits,
  syncProject,
  generateProjectBlockie,
  displayProjectWithBlockie,
  validateToken,
  getAuthenticatedUser
};

