/**
 * MoonIcon - Pure JavaScript SVG moon phase renderer
 * Converts the React/TSX moon icon to vanilla JavaScript
 */

/**
 * Create a moon icon SVG element
 * @param {number} phase - Moon phase (0-1)
 * @param {string} planetColor - Color for the lit portion
 * @param {string} zodiacColor - Color for the border
 * @param {number} [size=24] - Size in pixels
 * @param {string} [className=''] - Additional CSS classes
 * @returns {SVGElement}
 */
export function createMoonIcon(phase, planetColor, zodiacColor, size = 24, className = '') {
  const clipId = `moon-${Math.random().toString(36).substr(2, 9)}`;
  const p = phase % 1;
  
  const cx = 12;
  const cy = 12;
  const r = 10;
  
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('width', size);
  svg.setAttribute('height', size);
  svg.setAttribute('viewBox', '0 0 24 24');
  if (className) svg.setAttribute('class', className);
  
  // New Moon (dark)
  if (p < 0.0625 || p >= 0.9375) {
    const darkCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    darkCircle.setAttribute('cx', cx);
    darkCircle.setAttribute('cy', cy);
    darkCircle.setAttribute('r', r);
    darkCircle.setAttribute('fill', 'rgba(10, 14, 26, 0.9)');
    
    const borderCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    borderCircle.setAttribute('cx', cx);
    borderCircle.setAttribute('cy', cy);
    borderCircle.setAttribute('r', r);
    borderCircle.setAttribute('fill', 'none');
    borderCircle.setAttribute('stroke', zodiacColor);
    borderCircle.setAttribute('stroke-width', '1.5');
    borderCircle.setAttribute('opacity', '0.6');
    
    svg.appendChild(darkCircle);
    svg.appendChild(borderCircle);
    return svg;
  }
  
  // Full Moon (fully lit)
  if (p >= 0.4375 && p <= 0.5625) {
    svg.style.filter = `drop-shadow(0 0 4px ${planetColor}60)`;
    
    const litCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    litCircle.setAttribute('cx', cx);
    litCircle.setAttribute('cy', cy);
    litCircle.setAttribute('r', r);
    litCircle.setAttribute('fill', planetColor);
    
    const borderCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    borderCircle.setAttribute('cx', cx);
    borderCircle.setAttribute('cy', cy);
    borderCircle.setAttribute('r', r);
    borderCircle.setAttribute('fill', 'none');
    borderCircle.setAttribute('stroke', zodiacColor);
    borderCircle.setAttribute('stroke-width', '2');
    
    svg.appendChild(litCircle);
    svg.appendChild(borderCircle);
    return svg;
  }
  
  // Waxing phases (light grows from right)
  if (p < 0.5) {
    const progress = (p - 0.0625) / 0.375;
    const shadowX = cx - 20 + progress * 20;
    
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    const clipPath = document.createElementNS('http://www.w3.org/2000/svg', 'clipPath');
    clipPath.setAttribute('id', clipId);
    
    const clipCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    clipCircle.setAttribute('cx', cx);
    clipCircle.setAttribute('cy', cy);
    clipCircle.setAttribute('r', r);
    
    clipPath.appendChild(clipCircle);
    defs.appendChild(clipPath);
    
    const darkCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    darkCircle.setAttribute('cx', cx);
    darkCircle.setAttribute('cy', cy);
    darkCircle.setAttribute('r', r);
    darkCircle.setAttribute('fill', 'rgba(10, 14, 26, 0.9)');
    
    const litCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    litCircle.setAttribute('cx', shadowX + 20);
    litCircle.setAttribute('cy', cy);
    litCircle.setAttribute('r', r);
    litCircle.setAttribute('fill', planetColor);
    litCircle.setAttribute('clip-path', `url(#${clipId})`);
    
    const borderCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    borderCircle.setAttribute('cx', cx);
    borderCircle.setAttribute('cy', cy);
    borderCircle.setAttribute('r', r);
    borderCircle.setAttribute('fill', 'none');
    borderCircle.setAttribute('stroke', zodiacColor);
    borderCircle.setAttribute('stroke-width', '1.5');
    
    svg.appendChild(defs);
    svg.appendChild(darkCircle);
    svg.appendChild(litCircle);
    svg.appendChild(borderCircle);
    return svg;
  }
  
  // Waning phases (shadow grows from right)
  const progress = (p - 0.5625) / 0.375;
  const shadowX = cx + 20 - progress * 20;
  
  const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
  const clipPath = document.createElementNS('http://www.w3.org/2000/svg', 'clipPath');
  clipPath.setAttribute('id', clipId);
  
  const clipCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  clipCircle.setAttribute('cx', cx);
  clipCircle.setAttribute('cy', cy);
  clipCircle.setAttribute('r', r);
  
  clipPath.appendChild(clipCircle);
  defs.appendChild(clipPath);
  
  const litCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  litCircle.setAttribute('cx', cx);
  litCircle.setAttribute('cy', cy);
  litCircle.setAttribute('r', r);
  litCircle.setAttribute('fill', planetColor);
  
  const shadowCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  shadowCircle.setAttribute('cx', shadowX - 20);
  shadowCircle.setAttribute('cy', cy);
  shadowCircle.setAttribute('r', r);
  shadowCircle.setAttribute('fill', 'rgba(10, 14, 26, 0.9)');
  shadowCircle.setAttribute('clip-path', `url(#${clipId})`);
  
  const borderCircle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  borderCircle.setAttribute('cx', cx);
  borderCircle.setAttribute('cy', cy);
  borderCircle.setAttribute('r', r);
  borderCircle.setAttribute('fill', 'none');
  borderCircle.setAttribute('stroke', zodiacColor);
  borderCircle.setAttribute('stroke-width', '1.5');
  
  svg.appendChild(defs);
  svg.appendChild(litCircle);
  svg.appendChild(shadowCircle);
  svg.appendChild(borderCircle);
  return svg;
}

/**
 * Helper function to insert moon icon into a container
 * @param {HTMLElement} container - Container element
 * @param {number} phase - Moon phase (0-1)
 * @param {string} planetColor - Color for the lit portion
 * @param {string} zodiacColor - Color for the border
 * @param {number} [size=24] - Size in pixels
 * @param {string} [className=''] - Additional CSS classes
 */
export function insertMoonIcon(container, phase, planetColor, zodiacColor, size = 24, className = '') {
  const icon = createMoonIcon(phase, planetColor, zodiacColor, size, className);
  container.innerHTML = '';
  container.appendChild(icon);
}

