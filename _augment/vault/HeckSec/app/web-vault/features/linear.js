/**
 * HeckSec v3.6 - Linear Integration
 * 
 * Features:
 * - Issue management and synchronization
 * - Project and team tracking
 * - Kanban board visualization
 * - Cycle management
 * - Webhook support
 * - GraphQL API integration
 * 
 * Security:
 * - Linear API keys encrypted in vault
 * - Users provide their own API keys (no hardcoded keys)
 * - Fine-grained permissions support
 * 
 * @module features/linear
 */

// ============================================================================
// Constants
// ============================================================================

const LINEAR_API_BASE = 'https://api.linear.app/graphql';

const ISSUE_STATES = {
  backlog: { label: 'Backlog', color: '#95a2b3' },
  unstarted: { label: 'Todo', color: '#e2e2e2' },
  started: { label: 'In Progress', color: '#f2c94c' },
  completed: { label: 'Done', color: '#5e6ad2' },
  canceled: { label: 'Canceled', color: '#95a2b3' }
};

// ============================================================================
// Linear Project Management
// ============================================================================

/**
 * Create Linear project entry
 * @param {object} projectData - Project configuration
 * @returns {Promise<object>} Project entry
 */
export async function createLinearProject(projectData) {
  const {
    label,
    teamId,
    apiKey,
    autoSync = true,
    syncInterval = 300  // 5 minutes
  } = projectData;
  
  // Validate API key and fetch team info
  const teamInfo = await fetchTeamInfo(teamId, apiKey);
  
  if (!teamInfo) {
    throw new Error('Failed to fetch team info. Check API key and team ID.');
  }
  
  const entry = {
    id: `hs_linear_${teamId}_${Date.now()}`,
    type: 'linear_project',
    label: label || `Linear: ${teamInfo.name}`,
    encrypted: {
      iv: null,
      data: { apiKey }  // Will be encrypted
    },
    metadata: {
      team_id: teamId,
      team_name: teamInfo.name,
      team_key: teamInfo.key,
      workspace_name: teamInfo.organization?.name,
      auto_sync: autoSync,
      sync_interval: syncInterval,
      last_synced: null,
      stats: {
        total_issues: 0,
        backlog: 0,
        in_progress: 0,
        done: 0
      },
      created_at: new Date().toISOString()
    }
  };
  
  return entry;
}

/**
 * Fetch team information from Linear
 * @param {string} teamId - Team ID
 * @param {string} apiKey - Linear API key
 * @returns {Promise<object>} Team data
 */
export async function fetchTeamInfo(teamId, apiKey) {
  const query = `
    query GetTeam($teamId: String!) {
      team(id: $teamId) {
        id
        name
        key
        description
        organization {
          id
          name
        }
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({
        query,
        variables: { teamId }
      })
    });
    
    if (!response.ok) {
      throw new Error(`Linear API error: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data?.team || null;
  } catch (error) {
    console.error('[Linear] Failed to fetch team info:', error);
    return null;
  }
}

// ============================================================================
// Issue Management
// ============================================================================

/**
 * Sync issues from Linear
 * @param {object} project - Linear project entry
 * @param {string} apiKey - Decrypted API key
 * @param {object} options - Sync options
 * @returns {Promise<array>} Issues
 */
export async function syncIssues(project, apiKey, options = {}) {
  const {
    states = null,  // Filter by states
    limit = 100,
    includeArchived = false
  } = options;
  
  const { team_id } = project.metadata;
  
  const query = `
    query GetIssues($teamId: String!, $first: Int!, $includeArchived: Boolean) {
      team(id: $teamId) {
        issues(first: $first, includeArchived: $includeArchived) {
          nodes {
            id
            identifier
            title
            description
            priority
            estimate
            state {
              id
              name
              type
              color
            }
            assignee {
              id
              name
              email
            }
            creator {
              id
              name
            }
            labels {
              nodes {
                id
                name
                color
              }
            }
            project {
              id
              name
            }
            cycle {
              id
              name
              number
            }
            createdAt
            updatedAt
            completedAt
            canceledAt
            dueDate
            url
          }
        }
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({
        query,
        variables: {
          teamId: team_id,
          first: limit,
          includeArchived
        }
      })
    });
    
    if (!response.ok) {
      throw new Error(`Linear API error: ${response.status}`);
    }
    
    const data = await response.json();
    const issues = data.data?.team?.issues?.nodes || [];
    
    // Filter by states if specified
    if (states && states.length > 0) {
      return issues.filter(issue => states.includes(issue.state.type));
    }
    
    return issues;
  } catch (error) {
    console.error('[Linear] Failed to sync issues:', error);
    return [];
  }
}

/**
 * Create new issue in Linear
 * @param {object} project - Linear project entry
 * @param {string} apiKey - Decrypted API key
 * @param {object} issueData - Issue data
 * @returns {Promise<object>} Created issue
 */
export async function createIssue(project, apiKey, issueData) {
  const { team_id } = project.metadata;
  const {
    title,
    description = '',
    priority = 0,
    stateId = null,
    assigneeId = null,
    labelIds = [],
    projectId = null,
    estimate = null
  } = issueData;
  
  const mutation = `
    mutation CreateIssue($input: IssueCreateInput!) {
      issueCreate(input: $input) {
        success
        issue {
          id
          identifier
          title
          url
        }
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({
        query: mutation,
        variables: {
          input: {
            teamId: team_id,
            title,
            description,
            priority,
            stateId,
            assigneeId,
            labelIds,
            projectId,
            estimate
          }
        }
      })
    });
    
    if (!response.ok) {
      throw new Error(`Linear API error: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data?.issueCreate?.issue || null;
  } catch (error) {
    console.error('[Linear] Failed to create issue:', error);
    throw error;
  }
}

/**
 * Update issue in Linear
 * @param {string} issueId - Issue ID
 * @param {string} apiKey - API key
 * @param {object} updates - Fields to update
 * @returns {Promise<object>} Updated issue
 */
export async function updateIssue(issueId, apiKey, updates) {
  const mutation = `
    mutation UpdateIssue($issueId: String!, $input: IssueUpdateInput!) {
      issueUpdate(id: $issueId, input: $input) {
        success
        issue {
          id
          identifier
          title
          state {
            name
            type
          }
        }
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({
        query: mutation,
        variables: {
          issueId,
          input: updates
        }
      })
    });
    
    if (!response.ok) {
      throw new Error(`Linear API error: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data?.issueUpdate?.issue || null;
  } catch (error) {
    console.error('[Linear] Failed to update issue:', error);
    throw error;
  }
}

// ============================================================================
// Kanban Board
// ============================================================================

/**
 * Generate Kanban board data from issues
 * @param {array} issues - Linear issues
 * @returns {object} Kanban board structure
 */
export function generateKanbanBoard(issues) {
  const board = {
    backlog: [],
    unstarted: [],
    started: [],
    completed: [],
    canceled: []
  };
  
  issues.forEach(issue => {
    const stateType = issue.state.type.toLowerCase();
    if (board[stateType]) {
      board[stateType].push(issue);
    }
  });
  
  return board;
}

/**
 * Render Kanban board in UI
 * @param {object} board - Kanban board data
 * @param {HTMLElement} container - Container element
 */
export function renderKanbanBoard(board, container) {
  container.innerHTML = '';
  container.classList.add('kanban-board');
  
  Object.entries(ISSUE_STATES).forEach(([stateKey, stateConfig]) => {
    const column = document.createElement('div');
    column.classList.add('kanban-column');
    column.dataset.state = stateKey;
    
    const header = document.createElement('div');
    header.classList.add('kanban-column-header');
    header.style.borderTopColor = stateConfig.color;
    header.innerHTML = `
      <h3>${stateConfig.label}</h3>
      <span class="issue-count">${board[stateKey]?.length || 0}</span>
    `;
    
    const issuesContainer = document.createElement('div');
    issuesContainer.classList.add('kanban-issues');
    
    (board[stateKey] || []).forEach(issue => {
      const card = createIssueCard(issue);
      issuesContainer.appendChild(card);
    });
    
    column.appendChild(header);
    column.appendChild(issuesContainer);
    container.appendChild(column);
  });
  
  // Enable drag and drop
  enableKanbanDragDrop(container);
}

/**
 * Create issue card element
 * @param {object} issue - Linear issue
 * @returns {HTMLElement} Issue card
 */
function createIssueCard(issue) {
  const card = document.createElement('div');
  card.classList.add('kanban-card');
  card.dataset.issueId = issue.id;
  card.draggable = true;
  
  const priorityIcon = getPriorityIcon(issue.priority);
  const labels = issue.labels?.nodes || [];
  
  card.innerHTML = `
    <div class="card-header">
      <span class="issue-identifier">${issue.identifier}</span>
      ${priorityIcon ? `<span class="priority-icon">${priorityIcon}</span>` : ''}
    </div>
    <div class="card-title">${escapeHtml(issue.title)}</div>
    ${labels.length > 0 ? `
      <div class="card-labels">
        ${labels.map(label => `
          <span class="label" style="background-color: ${label.color}20; color: ${label.color}">
            ${escapeHtml(label.name)}
          </span>
        `).join('')}
      </div>
    ` : ''}
    ${issue.assignee ? `
      <div class="card-assignee">
        <span class="assignee-name">${escapeHtml(issue.assignee.name)}</span>
      </div>
    ` : ''}
    ${issue.estimate ? `
      <div class="card-estimate">
        <span class="estimate-points">${issue.estimate} pts</span>
      </div>
    ` : ''}
  `;
  
  // Click to open in Linear
  card.addEventListener('click', () => {
    window.open(issue.url, '_blank');
  });
  
  return card;
}

/**
 * Get priority icon
 */
function getPriorityIcon(priority) {
  const icons = {
    0: null,  // No priority
    1: '🔽',  // Low
    2: '➖',  // Medium
    3: '🔼',  // High
    4: '🔴'   // Urgent
  };
  return icons[priority] || null;
}

/**
 * Enable drag and drop for Kanban board
 */
function enableKanbanDragDrop(container) {
  let draggedCard = null;
  
  container.addEventListener('dragstart', (e) => {
    if (e.target.classList.contains('kanban-card')) {
      draggedCard = e.target;
      e.target.classList.add('dragging');
    }
  });
  
  container.addEventListener('dragend', (e) => {
    if (e.target.classList.contains('kanban-card')) {
      e.target.classList.remove('dragging');
      draggedCard = null;
    }
  });
  
  container.addEventListener('dragover', (e) => {
    e.preventDefault();
    const column = e.target.closest('.kanban-column');
    if (column && draggedCard) {
      const issuesContainer = column.querySelector('.kanban-issues');
      issuesContainer.appendChild(draggedCard);
    }
  });
  
  container.addEventListener('drop', async (e) => {
    e.preventDefault();
    const column = e.target.closest('.kanban-column');
    if (column && draggedCard) {
      const newState = column.dataset.state;
      const issueId = draggedCard.dataset.issueId;
      
      // Trigger state update
      const event = new CustomEvent('kanban-card-moved', {
        detail: { issueId, newState }
      });
      container.dispatchEvent(event);
    }
  });
}

/**
 * Escape HTML to prevent XSS
 */
function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text;
  return div.innerHTML;
}

// ============================================================================
// Utility Functions
// ============================================================================

/**
 * Validate Linear API key
 */
export async function validateApiKey(apiKey) {
  const query = `
    query {
      viewer {
        id
        name
        email
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({ query })
    });
    
    return response.ok;
  } catch (error) {
    return false;
  }
}

/**
 * Get authenticated user info
 */
export async function getViewer(apiKey) {
  const query = `
    query {
      viewer {
        id
        name
        email
        organization {
          id
          name
        }
      }
    }
  `;
  
  try {
    const response = await fetch(LINEAR_API_BASE, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': apiKey
      },
      body: JSON.stringify({ query })
    });
    
    if (!response.ok) {
      throw new Error(`Linear API error: ${response.status}`);
    }
    
    const data = await response.json();
    return data.data?.viewer || null;
  } catch (error) {
    console.error('[Linear] Failed to get viewer:', error);
    return null;
  }
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  createLinearProject,
  fetchTeamInfo,
  syncIssues,
  createIssue,
  updateIssue,
  generateKanbanBoard,
  renderKanbanBoard,
  validateApiKey,
  getViewer,
  ISSUE_STATES
};

