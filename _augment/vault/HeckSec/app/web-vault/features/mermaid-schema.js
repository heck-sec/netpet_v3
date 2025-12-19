/**
 * HeckSec v3.7 - Mermaid Schema Visualization
 * 
 * Features:
 * - Convert Supabase JSON to Mermaid ER diagrams
 * - Convert PostgreSQL schema to Mermaid
 * - Render Mermaid diagrams
 * - Export as .mmd and .png
 * - Tag schemas for project linking
 * 
 * @module features/mermaid-schema
 */

// ============================================================================
// Constants
// ============================================================================

const MERMAID_CDN = 'https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs';

// PostgreSQL to Mermaid type mapping
const PG_TYPE_MAP = {
  'integer': 'int',
  'bigint': 'bigint',
  'smallint': 'smallint',
  'numeric': 'decimal',
  'real': 'float',
  'double precision': 'double',
  'character varying': 'varchar',
  'character': 'char',
  'text': 'text',
  'boolean': 'boolean',
  'date': 'date',
  'timestamp': 'timestamp',
  'timestamp with time zone': 'timestamptz',
  'time': 'time',
  'uuid': 'uuid',
  'json': 'json',
  'jsonb': 'jsonb',
  'bytea': 'bytea',
  'array': 'array'
};

// ============================================================================
// Supabase JSON to Mermaid
// ============================================================================

/**
 * Convert Supabase JSON schema to Mermaid ER diagram
 * @param {object} supabaseSchema - Supabase schema JSON
 * @returns {string} Mermaid diagram code
 */
export function supabaseToMermaid(supabaseSchema) {
  let mermaid = 'erDiagram\n\n';
  
  // Extract tables
  const tables = supabaseSchema.tables || [];
  
  // Generate table definitions
  tables.forEach(table => {
    mermaid += `  ${sanitizeTableName(table.name)} {\n`;
    
    // Add columns
    (table.columns || []).forEach(column => {
      const type = mapSupabaseType(column.type);
      const constraints = [];
      
      if (column.is_primary_key) constraints.push('PK');
      if (column.is_unique) constraints.push('UK');
      if (!column.is_nullable) constraints.push('NOT NULL');
      if (column.default_value) constraints.push(`DEFAULT ${column.default_value}`);
      
      const constraintStr = constraints.length > 0 ? ` "${constraints.join(', ')}"` : '';
      mermaid += `    ${type} ${sanitizeColumnName(column.name)}${constraintStr}\n`;
    });
    
    mermaid += '  }\n\n';
  });
  
  // Generate relationships
  const relationships = extractRelationships(tables);
  relationships.forEach(rel => {
    mermaid += `  ${sanitizeTableName(rel.from)} ${rel.cardinality} ${sanitizeTableName(rel.to)} : "${rel.label}"\n`;
  });
  
  return mermaid;
}

/**
 * Map Supabase type to Mermaid type
 */
function mapSupabaseType(type) {
  const lowerType = type.toLowerCase();
  return PG_TYPE_MAP[lowerType] || type;
}

/**
 * Extract relationships from foreign keys
 */
function extractRelationships(tables) {
  const relationships = [];
  
  tables.forEach(table => {
    (table.foreign_keys || []).forEach(fk => {
      relationships.push({
        from: table.name,
        to: fk.referenced_table,
        cardinality: '||--o{',  // One-to-many
        label: fk.column_name
      });
    });
  });
  
  return relationships;
}

// ============================================================================
// PostgreSQL Schema to Mermaid
// ============================================================================

/**
 * Convert PostgreSQL CREATE TABLE statements to Mermaid
 * @param {string} sqlSchema - SQL schema
 * @returns {string} Mermaid diagram code
 */
export function postgresqlToMermaid(sqlSchema) {
  const tables = parseSQLSchema(sqlSchema);
  return tablesToMermaid(tables);
}

/**
 * Parse SQL schema into table objects
 */
function parseSQLSchema(sql) {
  const tables = [];
  const tableRegex = /CREATE TABLE\s+(\w+)\s*\(([\s\S]*?)\);/gi;
  
  let match;
  while ((match = tableRegex.exec(sql)) !== null) {
    const tableName = match[1];
    const columnsStr = match[2];
    
    const columns = parseColumns(columnsStr);
    const foreignKeys = parseForeignKeys(columnsStr);
    
    tables.push({
      name: tableName,
      columns,
      foreign_keys: foreignKeys
    });
  }
  
  return tables;
}

/**
 * Parse column definitions
 */
function parseColumns(columnsStr) {
  const columns = [];
  const lines = columnsStr.split(',').map(l => l.trim());
  
  lines.forEach(line => {
    // Skip constraints
    if (line.toUpperCase().startsWith('PRIMARY KEY') ||
        line.toUpperCase().startsWith('FOREIGN KEY') ||
        line.toUpperCase().startsWith('CONSTRAINT') ||
        line.toUpperCase().startsWith('UNIQUE')) {
      return;
    }
    
    const parts = line.split(/\s+/);
    if (parts.length < 2) return;
    
    const name = parts[0];
    const type = parts[1];
    const isPrimaryKey = line.toUpperCase().includes('PRIMARY KEY');
    const isUnique = line.toUpperCase().includes('UNIQUE');
    const isNullable = !line.toUpperCase().includes('NOT NULL');
    
    columns.push({
      name,
      type,
      is_primary_key: isPrimaryKey,
      is_unique: isUnique,
      is_nullable: isNullable
    });
  });
  
  return columns;
}

/**
 * Parse foreign key constraints
 */
function parseForeignKeys(columnsStr) {
  const foreignKeys = [];
  const fkRegex = /FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)\s*\((\w+)\)/gi;
  
  let match;
  while ((match = fkRegex.exec(columnsStr)) !== null) {
    foreignKeys.push({
      column_name: match[1],
      referenced_table: match[2],
      referenced_column: match[3]
    });
  }
  
  return foreignKeys;
}

/**
 * Convert table objects to Mermaid
 */
function tablesToMermaid(tables) {
  let mermaid = 'erDiagram\n\n';
  
  tables.forEach(table => {
    mermaid += `  ${sanitizeTableName(table.name)} {\n`;
    
    table.columns.forEach(column => {
      const type = mapSupabaseType(column.type);
      const constraints = [];
      
      if (column.is_primary_key) constraints.push('PK');
      if (column.is_unique) constraints.push('UK');
      if (!column.is_nullable) constraints.push('NOT NULL');
      
      const constraintStr = constraints.length > 0 ? ` "${constraints.join(', ')}"` : '';
      mermaid += `    ${type} ${sanitizeColumnName(column.name)}${constraintStr}\n`;
    });
    
    mermaid += '  }\n\n';
  });
  
  // Add relationships
  tables.forEach(table => {
    (table.foreign_keys || []).forEach(fk => {
      mermaid += `  ${sanitizeTableName(table.name)} ||--o{ ${sanitizeTableName(fk.referenced_table)} : "${fk.column_name}"\n`;
    });
  });
  
  return mermaid;
}

// ============================================================================
// Mermaid Rendering
// ============================================================================

/**
 * Initialize Mermaid library
 */
export async function initMermaid() {
  if (window.mermaid) return;
  
  try {
    const mermaid = await import(MERMAID_CDN);
    mermaid.default.initialize({
      startOnLoad: false,
      theme: 'dark',
      themeVariables: {
        primaryColor: '#00ff9f',
        primaryTextColor: '#e0e0e0',
        primaryBorderColor: '#00ff9f',
        lineColor: '#00ff9f',
        secondaryColor: '#1a1f3a',
        tertiaryColor: '#0f1429',
        background: '#0a0e27',
        mainBkg: '#0f1429',
        secondBkg: '#1a1f3a',
        textColor: '#e0e0e0',
        fontSize: '14px'
      }
    });
    window.mermaid = mermaid.default;
  } catch (error) {
    console.error('[Mermaid] Failed to load Mermaid library:', error);
    throw error;
  }
}

/**
 * Render Mermaid diagram
 * @param {string} mermaidCode - Mermaid diagram code
 * @param {HTMLElement} container - Container element
 * @returns {Promise<string>} SVG content
 */
export async function renderMermaid(mermaidCode, container) {
  await initMermaid();
  
  try {
    const { svg } = await window.mermaid.render('mermaid-diagram', mermaidCode);
    container.innerHTML = svg;
    return svg;
  } catch (error) {
    console.error('[Mermaid] Failed to render diagram:', error);
    container.innerHTML = `<div class="error">Failed to render diagram: ${error.message}</div>`;
    throw error;
  }
}

// ============================================================================
// Export Functions
// ============================================================================

/**
 * Export Mermaid diagram as .mmd file
 * @param {string} mermaidCode - Mermaid code
 * @param {string} filename - Filename
 */
export function exportMermaidFile(mermaidCode, filename = 'schema.mmd') {
  const blob = new Blob([mermaidCode], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/**
 * Export Mermaid diagram as PNG
 * @param {HTMLElement} svgContainer - Container with rendered SVG
 * @param {string} filename - Filename
 */
export async function exportMermaidPNG(svgContainer, filename = 'schema.png') {
  const svg = svgContainer.querySelector('svg');
  if (!svg) {
    throw new Error('No SVG found in container');
  }
  
  // Create canvas
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  
  // Get SVG dimensions
  const bbox = svg.getBBox();
  canvas.width = bbox.width + 40;
  canvas.height = bbox.height + 40;
  
  // Draw background
  ctx.fillStyle = '#0a0e27';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  
  // Convert SVG to image
  const svgData = new XMLSerializer().serializeToString(svg);
  const img = new Image();
  const svgBlob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(svgBlob);
  
  return new Promise((resolve, reject) => {
    img.onload = () => {
      ctx.drawImage(img, 20, 20);
      canvas.toBlob(blob => {
        const pngUrl = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = pngUrl;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
        URL.revokeObjectURL(pngUrl);
        resolve();
      });
    };
    img.onerror = reject;
    img.src = url;
  });
}

/**
 * Save schema to database
 * @param {object} schemaData - Schema data
 * @returns {Promise<object>} Saved schema
 */
export async function saveSchema(schemaData) {
  const {
    name,
    description = '',
    mermaidCode,
    sourceType,  // 'supabase', 'postgresql', 'manual'
    sourceData,
    tags = []
  } = schemaData;
  
  const schema = {
    id: `hs_schema_${Date.now()}`,
    name,
    description,
    mermaid_code: mermaidCode,
    source_type: sourceType,
    source_data: sourceData,
    tags,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };
  
  const response = await fetch('/api/schemas', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(schema)
  });
  
  if (!response.ok) {
    throw new Error(`Failed to save schema: ${response.status}`);
  }
  
  return await response.json();
}

// ============================================================================
// Helper Functions
// ============================================================================

function sanitizeTableName(name) {
  return name.replace(/[^a-zA-Z0-9_]/g, '_');
}

function sanitizeColumnName(name) {
  return name.replace(/[^a-zA-Z0-9_]/g, '_');
}

// ============================================================================
// Export all functions
// ============================================================================

export default {
  supabaseToMermaid,
  postgresqlToMermaid,
  initMermaid,
  renderMermaid,
  exportMermaidFile,
  exportMermaidPNG,
  saveSchema
};

