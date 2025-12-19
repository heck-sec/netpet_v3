/**
 * HeckSec v3.7 - Universal Tagging System
 * 
 * Features:
 * - Tag any entity (vault entries, schemas, projects, devices, notes)
 * - Auto-generated tag index for fast search
 * - Tag suggestions based on existing tags
 * - Cross-entity navigation via tags
 * - Offline-first with JSON storage
 * 
 * @module features/tagging
 */

// ============================================================================
// Constants
// ============================================================================

const TAG_INDEX_FILE = '/data/tags.json';
const TAG_REGEX = /^[a-z0-9-_]+$/i;
const MAX_TAG_LENGTH = 50;

// Entity types that can be tagged
const TAGGABLE_ENTITIES = {
  vault_entry: 'Vault Entry',
  schema: 'Database Schema',
  project: 'Project',
  device: 'Device',
  note: 'Note',
  context: 'Context',
  kanban_board: 'Kanban Board',
  linear_project: 'Linear Project',
  github_project: 'GitHub Project'
};

// ============================================================================
// Tag Index Management
// ============================================================================

/**
 * Load tag index from storage
 * @returns {Promise<object>} Tag index
 */
export async function loadTagIndex() {
  try {
    const response = await fetch(TAG_INDEX_FILE);
    if (!response.ok) {
      return createEmptyIndex();
    }
    return await response.json();
  } catch (error) {
    console.warn('[Tagging] Failed to load tag index, creating new:', error);
    return createEmptyIndex();
  }
}

/**
 * Save tag index to storage
 * @param {object} index - Tag index
 */
export async function saveTagIndex(index) {
  try {
    const response = await fetch('/api/tags/index', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(index)
    });
    if (!response.ok) {
      throw new Error(`Failed to save tag index: ${response.status}`);
    }
  } catch (error) {
    console.error('[Tagging] Failed to save tag index:', error);
    throw error;
  }
}

/**
 * Create empty tag index
 */
function createEmptyIndex() {
  return {
    version: '1.0',
    updated_at: new Date().toISOString(),
    tags: {},  // tag -> [entities]
    entities: {}  // entity_id -> [tags]
  };
}

/**
 * Rebuild entire tag index from all entities
 * @returns {Promise<object>} Rebuilt index
 */
export async function rebuildTagIndex() {
  const index = createEmptyIndex();
  
  // Fetch all taggable entities
  const entities = await fetchAllTaggableEntities();
  
  // Build index
  entities.forEach(entity => {
    if (entity.tags && Array.isArray(entity.tags)) {
      addEntityToIndex(index, entity.id, entity.type, entity.tags);
    }
  });
  
  await saveTagIndex(index);
  return index;
}

// ============================================================================
// Tag Operations
// ============================================================================

/**
 * Add tags to entity
 * @param {string} entityId - Entity ID
 * @param {string} entityType - Entity type
 * @param {array} tags - Tags to add
 */
export async function addTags(entityId, entityType, tags) {
  // Validate tags
  const validTags = tags.filter(tag => validateTag(tag));
  if (validTags.length === 0) return;
  
  // Load index
  const index = await loadTagIndex();
  
  // Get existing tags for entity
  const existingTags = index.entities[entityId] || [];
  
  // Merge tags (deduplicate)
  const allTags = [...new Set([...existingTags, ...validTags])];
  
  // Update index
  addEntityToIndex(index, entityId, entityType, allTags);
  
  // Save index
  await saveTagIndex(index);
  
  // Update entity in database
  await updateEntityTags(entityId, entityType, allTags);
}

/**
 * Remove tags from entity
 * @param {string} entityId - Entity ID
 * @param {array} tags - Tags to remove
 */
export async function removeTags(entityId, tags) {
  const index = await loadTagIndex();
  
  // Get existing tags
  const existingTags = index.entities[entityId] || [];
  
  // Remove specified tags
  const remainingTags = existingTags.filter(tag => !tags.includes(tag));
  
  // Remove entity from old tags
  tags.forEach(tag => {
    if (index.tags[tag]) {
      index.tags[tag] = index.tags[tag].filter(e => e.id !== entityId);
      if (index.tags[tag].length === 0) {
        delete index.tags[tag];
      }
    }
  });
  
  // Update entity tags
  if (remainingTags.length > 0) {
    index.entities[entityId] = remainingTags;
  } else {
    delete index.entities[entityId];
  }
  
  await saveTagIndex(index);
}

/**
 * Replace all tags for entity
 * @param {string} entityId - Entity ID
 * @param {string} entityType - Entity type
 * @param {array} tags - New tags
 */
export async function setTags(entityId, entityType, tags) {
  const index = await loadTagIndex();
  
  // Remove entity from all old tags
  const oldTags = index.entities[entityId] || [];
  oldTags.forEach(tag => {
    if (index.tags[tag]) {
      index.tags[tag] = index.tags[tag].filter(e => e.id !== entityId);
      if (index.tags[tag].length === 0) {
        delete index.tags[tag];
      }
    }
  });
  
  // Validate and add new tags
  const validTags = tags.filter(tag => validateTag(tag));
  addEntityToIndex(index, entityId, entityType, validTags);
  
  await saveTagIndex(index);
  await updateEntityTags(entityId, entityType, validTags);
}

/**
 * Get tags for entity
 * @param {string} entityId - Entity ID
 * @returns {Promise<array>} Tags
 */
export async function getTags(entityId) {
  const index = await loadTagIndex();
  return index.entities[entityId] || [];
}

/**
 * Get all entities with tag
 * @param {string} tag - Tag to search
 * @returns {Promise<array>} Entities
 */
export async function getEntitiesByTag(tag) {
  const index = await loadTagIndex();
  return index.tags[tag] || [];
}

/**
 * Get all entities with any of the tags
 * @param {array} tags - Tags to search
 * @returns {Promise<array>} Entities
 */
export async function getEntitiesByTags(tags) {
  const index = await loadTagIndex();
  const entityMap = new Map();
  
  tags.forEach(tag => {
    const entities = index.tags[tag] || [];
    entities.forEach(entity => {
      if (!entityMap.has(entity.id)) {
        entityMap.set(entity.id, { ...entity, matchedTags: [] });
      }
      entityMap.get(entity.id).matchedTags.push(tag);
    });
  });
  
  // Sort by number of matched tags (descending)
  return Array.from(entityMap.values()).sort((a, b) => 
    b.matchedTags.length - a.matchedTags.length
  );
}

/**
 * Search tags by prefix
 * @param {string} prefix - Tag prefix
 * @returns {Promise<array>} Matching tags
 */
export async function searchTags(prefix) {
  const index = await loadTagIndex();
  const lowerPrefix = prefix.toLowerCase();
  
  return Object.keys(index.tags)
    .filter(tag => tag.toLowerCase().startsWith(lowerPrefix))
    .sort()
    .map(tag => ({
      tag,
      count: index.tags[tag].length
    }));
}

/**
 * Get all tags with counts
 * @returns {Promise<array>} All tags
 */
export async function getAllTags() {
  const index = await loadTagIndex();
  
  return Object.entries(index.tags)
    .map(([tag, entities]) => ({
      tag,
      count: entities.length
    }))
    .sort((a, b) => b.count - a.count);
}

/**
 * Get tag suggestions based on entity type and existing tags
 * @param {string} entityType - Entity type
 * @param {array} currentTags - Current tags
 * @returns {Promise<array>} Suggested tags
 */
export async function getSuggestedTags(entityType, currentTags = []) {
  const index = await loadTagIndex();
  const suggestions = new Map();
  
  // Find entities of same type
  Object.entries(index.entities).forEach(([entityId, tags]) => {
    // Check if entity has any current tags (related entities)
    const hasCommonTag = tags.some(tag => currentTags.includes(tag));
    
    if (hasCommonTag) {
      tags.forEach(tag => {
        if (!currentTags.includes(tag)) {
          suggestions.set(tag, (suggestions.get(tag) || 0) + 1);
        }
      });
    }
  });
  
  // Sort by frequency
  return Array.from(suggestions.entries())
    .map(([tag, count]) => ({ tag, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 10);
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * Validate tag format
 */
function validateTag(tag) {
  if (typeof tag !== 'string') return false;
  if (tag.length === 0 || tag.length > MAX_TAG_LENGTH) return false;
  return TAG_REGEX.test(tag);
}

/**
 * Add entity to index
 */
function addEntityToIndex(index, entityId, entityType, tags) {
  // Update entity -> tags mapping
  index.entities[entityId] = tags;
  
  // Update tag -> entities mapping
  tags.forEach(tag => {
    if (!index.tags[tag]) {
      index.tags[tag] = [];
    }
    
    // Remove existing entry if present
    index.tags[tag] = index.tags[tag].filter(e => e.id !== entityId);
    
    // Add new entry
    index.tags[tag].push({
      id: entityId,
      type: entityType,
      updated_at: new Date().toISOString()
    });
  });
  
  index.updated_at = new Date().toISOString();
}

/**
 * Fetch all taggable entities from database
 */
async function fetchAllTaggableEntities() {
  const response = await fetch('/api/tags/entities');
  if (!response.ok) {
    throw new Error(`Failed to fetch entities: ${response.status}`);
  }
  return await response.json();
}

/**
 * Update entity tags in database
 */
async function updateEntityTags(entityId, entityType, tags) {
  const response = await fetch(`/api/tags/entities/${entityId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: entityType, tags })
  });
  if (!response.ok) {
    throw new Error(`Failed to update entity tags: ${response.status}`);
  }
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  loadTagIndex,
  saveTagIndex,
  rebuildTagIndex,
  addTags,
  removeTags,
  setTags,
  getTags,
  getEntitiesByTag,
  getEntitiesByTags,
  searchTags,
  getAllTags,
  getSuggestedTags,
  TAGGABLE_ENTITIES
};

