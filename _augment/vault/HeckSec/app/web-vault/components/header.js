/**
 * HeckSec Header Component
 * Three separate dropdowns: Moon Phase | Planetary Hour | Zodiac Sign
 * Each with their own trigger and dropdown content
 */

import { 
  getMoonPhase, 
  getUpcomingMoonPhases, 
  getPlanetaryHour,
  fetchPlanetaryHourAPI,
  getCurrentZodiacSign,
  getPlanetaryPositions,
  ZODIAC_COLORS,
  PLANET_COLORS
} from '../utils/lunar-utils.js';
import { createMoonIcon } from './moon-icon.js';

export class HeckSecHeader {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    if (!this.container) {
      console.error(`[HeckSecHeader] Container #${containerId} not found`);
      return;
    }
    
    this.moonPhase = null;
    this.planetaryHour = null;
    this.planetaryHours = []; // All 24 hours
    this.zodiacSign = '';
    this.planetPositions = [];
    this.upcomingPhases = [];
    
    this.openDropdown = null; // Track which dropdown is open
    
    this.init();
  }
  
  async init() {
    await this.updateData();
    this.render();
    this.attachEventListeners();
    
    // Update every minute
    setInterval(() => this.updateData(), 60000);
  }
  
  async updateData() {
    this.moonPhase = getMoonPhase();
    this.zodiacSign = getCurrentZodiacSign();
    this.planetPositions = getPlanetaryPositions();
    this.upcomingPhases = getUpcomingMoonPhases();
    
    // Try to fetch real planetary hour data
    try {
      const apiHour = await fetchPlanetaryHourAPI(29.7601, -95.3701);
      this.planetaryHour = apiHour || getPlanetaryHour();
    } catch (err) {
      console.warn('[HeckSecHeader] API fetch failed, using calculated hour:', err);
      this.planetaryHour = getPlanetaryHour();
    }
    
    // Generate all 24 planetary hours
    this.generateAllPlanetaryHours();
  }
  
  generateAllPlanetaryHours() {
    // Chaldean order
    const chaldeanOrder = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"];
    const now = new Date();
    const dayOfWeek = now.getUTCDay();
    const dayRulers = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"];
    const dayRuler = dayRulers[dayOfWeek];
    const dayStart = chaldeanOrder.indexOf(dayRuler);
    
    this.planetaryHours = [];
    for (let hour = 0; hour < 24; hour++) {
      const planetIndex = (dayStart + hour) % 7;
      const planet = chaldeanOrder[planetIndex];
      
      const startTime = new Date(now);
      startTime.setUTCHours(hour, 0, 0, 0);
      
      const endTime = new Date(startTime);
      endTime.setUTCHours(endTime.getUTCHours() + 1);
      
      const isCurrent = now >= startTime && now < endTime;
      
      this.planetaryHours.push({
        planet,
        symbol: this.getPlanetSymbol(planet),
        color: PLANET_COLORS[planet] || '#00f5ff',
        startTime,
        endTime,
        isCurrent
      });
    }
  }
  
  getPlanetSymbol(planet) {
    const symbols = {
      Sun: "☉",
      Moon: "☾",
      Mars: "♂",
      Mercury: "☿",
      Jupiter: "♃",
      Venus: "♀",
      Saturn: "♄"
    };
    return symbols[planet] || "⭐";
  }
  
  render() {
    if (!this.moonPhase || !this.planetaryHour) return;
    
    const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
    
    this.container.innerHTML = `
      <div class="hecksec-header" style="
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 20px;
        padding: 12px 20px;
        background: var(--bg-secondary);
        border-bottom: 1px solid var(--border-color);
        border-top: 1px solid var(--border-color);
        position: relative;
      ">
        <!-- Moon Phase Dropdown -->
        <div class="header-dropdown moon-dropdown" style="position: relative; flex: 1;">
          <button class="header-trigger" data-dropdown="moon" style="
            display: flex;
            align-items: center;
            gap: 8px;
            background: transparent;
            border: 1px solid rgba(51, 65, 85, 0.3);
            padding: 8px 12px;
            cursor: pointer;
            transition: all 0.2s;
            color: var(--text-secondary);
            font-size: 14px;
            width: 100%;
            font-family: 'Courier New', monospace;
          ">
            <span class="moon-icon-container"></span>
            <span style="color: var(--text-accent); font-weight: bold;">${this.moonPhase.name} ${this.moonPhase.percentage}%</span>
            <span style="margin-left: auto;">▼</span>
          </button>
          
          <div class="header-dropdown-content" data-dropdown-content="moon" style="
            display: none;
            position: absolute;
            top: calc(100% + 8px);
            left: 0;
            width: 320px;
            background: rgba(10, 14, 26, 0.95);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(0, 245, 255, 0.3);
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);
            z-index: 1000;
            padding: 16px;
          ">
            <h3 style="font-size: 12px; font-weight: bold; color: #00f5ff; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; text-transform: uppercase; letter-spacing: 1px;">
              <span aria-hidden="true">🌙</span>
              <span>MOON PHASE</span>
            </h3>
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 12px;">
              <span class="moon-phase-icon-large"></span>
              <div>
                <p style="font-size: 16px; font-weight: bold; color: #e2e8f0; margin: 0;">${this.moonPhase.name}</p>
                <p style="font-size: 14px; color: #94a3b8; margin: 0;">${this.moonPhase.percentage}% illuminated</p>
              </div>
            </div>
            
            <!-- Horizontal scroll of upcoming phases -->
            <div style="overflow-x: auto; scrollbar-width: thin; scrollbar-color: #334155 transparent;">
              <div style="display: flex; gap: 8px; padding-bottom: 8px;">
                ${this.upcomingPhases.map((phase, index) => `
                  <div class="upcoming-phase-${index}" style="
                    flex-shrink: 0;
                    padding: 8px;
                    border: 1px solid ${phase.name === this.moonPhase.name ? '#00f5ff' : 'rgba(51, 65, 85, 0.3)'};
                    background: ${phase.name === this.moonPhase.name ? 'rgba(0, 245, 255, 0.1)' : 'transparent'};
                    text-align: center;
                  ">
                    <div class="upcoming-phase-icon-${index}" style="margin-bottom: 4px;"></div>
                    <p style="font-size: 11px; color: #94a3b8; margin: 0; white-space: nowrap;">${phase.name}</p>
                    ${phase.nextDate ? `
                      <p style="font-size: 10px; color: #64748b; margin: 0;">
                        ${phase.nextDate.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                      </p>
                    ` : ''}
                  </div>
                `).join('')}
              </div>
            </div>
          </div>
        </div>
        
        <!-- Planetary Hour Dropdown -->
        <div class="header-dropdown planetary-dropdown" style="position: relative; flex: 1;">
          <button class="header-trigger" data-dropdown="planetary" style="
            display: flex;
            align-items: center;
            gap: 8px;
            background: transparent;
            border: 1px solid rgba(51, 65, 85, 0.3);
            padding: 8px 12px;
            cursor: pointer;
            transition: all 0.2s;
            color: var(--text-secondary);
            font-size: 14px;
            width: 100%;
            font-family: 'Courier New', monospace;
          ">
            <div style="
              width: 12px;
              height: 12px;
              border-radius: 50%;
              background-color: ${this.planetaryHour.color};
              box-shadow: 0 0 8px ${this.planetaryHour.color};
            "></div>
            <span style="color: var(--text-accent); font-weight: bold;">${this.planetaryHour.symbol} ${this.planetaryHour.planet} Hour</span>
            <span style="margin-left: auto;">▼</span>
          </button>
          
          <div class="header-dropdown-content" data-dropdown-content="planetary" style="
            display: none;
            position: absolute;
            top: calc(100% + 8px);
            left: 0;
            width: 320px;
            background: rgba(10, 14, 26, 0.95);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(255, 0, 255, 0.3);
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);
            z-index: 1000;
            padding: 16px;
          ">
            <h3 style="font-size: 12px; font-weight: bold; color: #ff00ff; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; text-transform: uppercase; letter-spacing: 1px;">
              <span aria-hidden="true">⏰</span>
              <span>PLANETARY HOUR</span>
            </h3>
            <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 12px;">
              <div style="
                width: 16px;
                height: 16px;
                border-radius: 50%;
                background-color: ${this.planetaryHour.color};
                box-shadow: 0 0 12px ${this.planetaryHour.color};
              "></div>
              <div>
                <p style="font-size: 16px; font-weight: bold; color: #e2e8f0; margin: 0;">
                  ${this.planetaryHour.symbol} ${this.planetaryHour.planet} Hour
                </p>
                <p style="font-size: 14px; color: #94a3b8; margin: 0;">
                  ${this.planetaryHour.startTime.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })}
                  - 
                  ${this.planetaryHour.endTime.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })}
                  UTC
                </p>
              </div>
            </div>
            
            <!-- All 24 hours scrollable -->
            <div style="max-height: 300px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #334155 transparent;">
              ${this.planetaryHours.map(hour => `
                <div style="
                  display: flex;
                  align-items: center;
                  justify-content: space-between;
                  padding: 8px;
                  margin-bottom: 4px;
                  background: ${hour.isCurrent ? 'rgba(255, 0, 255, 0.1)' : 'transparent'};
                  border: 1px solid ${hour.isCurrent ? '#ff00ff' : 'transparent'};
                ">
                  <div style="display: flex; align-items: center; gap: 8px;">
                    <div style="
                      width: 8px;
                      height: 8px;
                      border-radius: 50%;
                      background-color: ${hour.color};
                      box-shadow: 0 0 6px ${hour.color};
                    "></div>
                    <span style="color: #e2e8f0; font-size: 13px;">${hour.symbol} ${hour.planet}</span>
                  </div>
                  <span style="color: #94a3b8; font-size: 12px;">
                    ${hour.startTime.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false })}
                  </span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>
        
        <!-- Zodiac Dropdown -->
        <div class="header-dropdown zodiac-dropdown" style="position: relative; flex: 1;">
          <button class="header-trigger" data-dropdown="zodiac" style="
            display: flex;
            align-items: center;
            gap: 8px;
            background: transparent;
            border: 1px solid rgba(51, 65, 85, 0.3);
            padding: 8px 12px;
            cursor: pointer;
            transition: all 0.2s;
            color: var(--text-secondary);
            font-size: 14px;
            width: 100%;
            font-family: 'Courier New', monospace;
          ">
            <span style="font-size: 16px;">♈</span>
            <span style="color: var(--text-accent); font-weight: bold;">${this.zodiacSign}</span>
            <span style="margin-left: auto;">▼</span>
          </button>
          
          <div class="header-dropdown-content" data-dropdown-content="zodiac" style="
            display: none;
            position: absolute;
            top: calc(100% + 8px);
            right: 0;
            width: 320px;
            background: rgba(10, 14, 26, 0.95);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(0, 255, 0, 0.3);
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);
            z-index: 1000;
            padding: 16px;
          ">
            <h3 style="font-size: 12px; font-weight: bold; color: #00ff00; margin-bottom: 12px; display: flex; align-items: center; gap: 8px; text-transform: uppercase; letter-spacing: 1px;">
              <span aria-hidden="true">♈</span>
              <span>ZODIAC POSITIONS</span>
            </h3>
            <div style="margin-bottom: 16px;">
              <p style="font-size: 16px; font-weight: bold; color: ${zodiacColor}; margin: 0;">
                Current Sign: ${this.zodiacSign}
              </p>
            </div>
            
            <h4 style="font-size: 11px; font-weight: bold; color: #00d4ff; margin-bottom: 8px; text-transform: uppercase;">▼ PLANETARY POSITIONS</h4>
            
            <div style="max-height: 250px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #334155 transparent;">
              ${this.planetPositions.map(planet => `
                <div style="display: flex; align-items: center; justify-content: space-between; font-size: 14px; padding: 6px 0; border-bottom: 1px solid rgba(51, 65, 85, 0.2);">
                  <span style="display: flex; align-items: center; gap: 8px;">
                    <span style="color: ${planet.color};" aria-hidden="true">${planet.symbol}</span>
                    <span style="color: #e2e8f0;">${planet.planet}</span>
                  </span>
                  <span style="color: #94a3b8;">${planet.degree}° ${planet.sign}</span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>
      </div>
    `;
    
    // Insert moon icons
    this.renderMoonIcons();
  }
  
  renderMoonIcons() {
    const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
    
    // Main moon icon in trigger
    const iconContainer = this.container.querySelector('.moon-icon-container');
    if (iconContainer) {
      const icon = createMoonIcon(this.moonPhase.phase, this.planetaryHour.color, zodiacColor, 20);
      iconContainer.appendChild(icon);
    }
    
    // Large moon icon in dropdown
    const largeIcon = this.container.querySelector('.moon-phase-icon-large');
    if (largeIcon) {
      const icon = createMoonIcon(this.moonPhase.phase, this.planetaryHour.color, zodiacColor, 32);
      largeIcon.appendChild(icon);
    }
    
    // Upcoming phase icons
    this.upcomingPhases.forEach((phase, index) => {
      const iconContainer = this.container.querySelector(`.upcoming-phase-icon-${index}`);
      if (iconContainer) {
        const icon = createMoonIcon(phase.phase, this.planetaryHour.color, zodiacColor, 20);
        iconContainer.appendChild(icon);
      }
    });
  }
  
  attachEventListeners() {
    // Toggle dropdowns
    const triggers = this.container.querySelectorAll('.header-trigger');
    triggers.forEach(trigger => {
      trigger.addEventListener('click', (e) => {
        e.stopPropagation();
        const dropdownName = trigger.dataset.dropdown;
        this.toggleDropdown(dropdownName);
      });
      
      // Hover effects
      trigger.addEventListener('mouseenter', () => {
        trigger.style.borderColor = 'rgba(0, 245, 255, 0.5)';
        trigger.style.background = 'rgba(0, 245, 255, 0.05)';
      });
      trigger.addEventListener('mouseleave', () => {
        trigger.style.borderColor = 'rgba(51, 65, 85, 0.3)';
        trigger.style.background = 'transparent';
      });
    });
    
    // Close on click outside
    document.addEventListener('click', (e) => {
      if (!this.container.contains(e.target)) {
        this.closeAllDropdowns();
      }
    });
    
    // Prevent dropdown close when clicking inside dropdown
    const dropdownContents = this.container.querySelectorAll('.header-dropdown-content');
    dropdownContents.forEach(content => {
      content.addEventListener('click', (e) => {
        e.stopPropagation();
      });
    });
  }
  
  toggleDropdown(dropdownName) {
    const content = this.container.querySelector(`[data-dropdown-content="${dropdownName}"]`);
    
    if (this.openDropdown === dropdownName) {
      // Close if already open
      content.style.display = 'none';
      this.openDropdown = null;
    } else {
      // Close all others and open this one
      this.closeAllDropdowns();
      content.style.display = 'block';
      this.openDropdown = dropdownName;
    }
  }
  
  closeAllDropdowns() {
    const contents = this.container.querySelectorAll('.header-dropdown-content');
    contents.forEach(content => {
      content.style.display = 'none';
    });
    this.openDropdown = null;
  }
}

// Export initialization function
export function initHeckSecHeader(containerId = 'hecksecHeader') {
  return new HeckSecHeader(containerId);
}
