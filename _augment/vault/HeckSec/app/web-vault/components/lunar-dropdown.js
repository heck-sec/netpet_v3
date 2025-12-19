/**
 * LunarDropdown - Pure JavaScript lunar information dropdown
 * Converts the React/TSX lunar dropdown to vanilla JavaScript
 */

import { 
  getMoonPhase, 
  getUpcomingMoonPhases, 
  getPlanetaryHour,
  fetchPlanetaryHourAPI,
  getCurrentZodiacSign,
  getPlanetaryPositions,
  ZODIAC_COLORS 
} from '../utils/lunar-utils.js';
import { createMoonIcon } from './moon-icon.js';

export class LunarDropdown {
  constructor(containerId) {
    this.container = document.getElementById(containerId);
    if (!this.container) {
      console.error(`[LunarDropdown] Container #${containerId} not found`);
      return;
    }
    
    this.isOpen = false;
    this.moonPhase = null;
    this.planetaryHour = null;
    this.zodiacSign = '';
    this.planetPositions = [];
    this.upcomingPhases = [];
    this.showAllPlanets = false;
    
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
    
    // Try to fetch real planetary hour data (Houston coordinates as default)
    try {
      const apiHour = await fetchPlanetaryHourAPI(29.7601, -95.3701);
      this.planetaryHour = apiHour || getPlanetaryHour();
    } catch (err) {
      console.warn('[LunarDropdown] API fetch failed, using calculated hour:', err);
      this.planetaryHour = getPlanetaryHour();
    }
    
    if (this.container.querySelector('.lunar-dropdown-trigger')) {
      this.updateTriggerButton();
    }
  }
  
  render() {
    if (!this.moonPhase || !this.planetaryHour) return;
    
    const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
    
    this.container.innerHTML = `
      <div class="lunar-dropdown-wrapper" style="position: relative;">
        <!-- Trigger Button -->
        <button 
          class="lunar-dropdown-trigger"
          aria-label="Lunar information: ${this.moonPhase.name} ${this.moonPhase.percentage}%, ${this.planetaryHour.planet} hour, ${this.zodiacSign}. Press Enter to expand."
          aria-expanded="false"
          aria-haspopup="true"
          style="
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 12px;
            border-radius: 8px;
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(51, 65, 85, 0.3);
            cursor: pointer;
            transition: all 0.2s;
            color: var(--text-secondary);
            font-size: 14px;
          "
        >
          <span class="moon-icon-container"></span>
          <span class="lunar-text" style="display: none;">
            ${this.moonPhase.name} ${this.moonPhase.percentage}%
          </span>
          <svg class="chevron-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="transition: transform 0.2s;">
            <polyline points="6 9 12 15 18 9"></polyline>
          </svg>
        </button>
        
        <!-- Dropdown Content -->
        <div 
          class="lunar-dropdown-content"
          role="dialog"
          aria-label="Lunar and planetary information"
          style="
            display: none;
            position: absolute;
            top: calc(100% + 8px);
            right: 0;
            width: 320px;
            background: rgba(10, 14, 26, 0.95);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(0, 245, 255, 0.3);
            border-radius: 8px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.5);
            z-index: 1000;
            overflow: hidden;
          "
        >
          ${this.renderDropdownContent()}
        </div>
      </div>
    `;
    
    // Insert moon icon
    const iconContainer = this.container.querySelector('.moon-icon-container');
    const moonIcon = createMoonIcon(
      this.moonPhase.phase,
      this.planetaryHour.color,
      zodiacColor,
      24
    );
    iconContainer.appendChild(moonIcon);
    
    // Show text on larger screens
    const mediaQuery = window.matchMedia('(min-width: 640px)');
    const lunarText = this.container.querySelector('.lunar-text');
    if (mediaQuery.matches) {
      lunarText.style.display = 'inline';
    }
    mediaQuery.addEventListener('change', (e) => {
      lunarText.style.display = e.matches ? 'inline' : 'none';
    });
  }
  
  renderDropdownContent() {
    const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
    
    return `
      <!-- Moon Phase Section -->
      <div style="padding: 16px; border-bottom: 1px solid rgba(51, 65, 85, 0.3);">
        <h3 style="font-size: 12px; font-weight: bold; color: #00f5ff; margin-bottom: 12px; display: flex; align-items: center; gap: 8px;">
          <span aria-hidden="true">🌙</span>
          <span>MOON PHASE</span>
        </h3>
        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 12px;">
          <span class="moon-phase-icon"></span>
          <div>
            <p style="font-size: 16px; font-weight: bold; color: #e2e8f0; margin: 0;">${this.moonPhase.name}</p>
            <p style="font-size: 14px; color: #94a3b8; margin: 0;">${this.moonPhase.percentage}% illuminated</p>
          </div>
        </div>
        
        <!-- Upcoming Phases Scroller -->
        <div style="overflow-x: auto; scrollbar-width: thin; scrollbar-color: #334155 transparent;">
          <div style="display: flex; gap: 8px; padding-bottom: 8px;">
            ${this.upcomingPhases.map((phase, index) => `
              <div 
                class="upcoming-phase-${index}"
                style="
                  flex-shrink: 0;
                  padding: 8px;
                  border-radius: 4px;
                  border: 1px solid ${phase.name === this.moonPhase.name ? '#00f5ff' : 'rgba(51, 65, 85, 0.3)'};
                  background: ${phase.name === this.moonPhase.name ? 'rgba(0, 245, 255, 0.1)' : 'transparent'};
                "
              >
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
      
      <!-- Planetary Hour Section -->
      <div style="padding: 16px; border-bottom: 1px solid rgba(51, 65, 85, 0.3);">
        <h3 style="font-size: 12px; font-weight: bold; color: #ff00ff; margin-bottom: 8px; display: flex; align-items: center; gap: 8px;">
          <span aria-hidden="true">⏰</span>
          <span>PLANETARY HOUR</span>
        </h3>
        <div style="display: flex; align-items: center; gap: 12px;">
          <div 
            style="
              width: 12px;
              height: 12px;
              border-radius: 50%;
              background-color: ${this.planetaryHour.color};
              box-shadow: 0 0 8px ${this.planetaryHour.color};
            "
            aria-hidden="true"
          ></div>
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
      </div>
      
      <!-- Zodiac Section -->
      <div style="padding: 16px;">
        <h3 style="font-size: 12px; font-weight: bold; color: #00ff00; margin-bottom: 8px; display: flex; align-items: center; gap: 8px;">
          <span aria-hidden="true">♈</span>
          <span>ZODIAC POSITIONS</span>
        </h3>
        <div style="margin-bottom: 12px;">
          <p style="font-size: 16px; font-weight: bold; color: ${zodiacColor}; margin: 0;">
            Current Sign: ${this.zodiacSign}
          </p>
        </div>
        
        <!-- Planetary Positions Toggle -->
        <button 
          class="toggle-planets-btn"
          style="
            font-size: 14px;
            color: #00f5ff;
            background: none;
            border: none;
            cursor: pointer;
            padding: 4px 8px;
            margin-bottom: 8px;
            transition: color 0.2s;
          "
          aria-expanded="false"
        >
          ▶ Planetary Positions
        </button>
        
        <div class="planetary-positions" style="display: none; max-height: 192px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #334155 transparent;">
          ${this.planetPositions.map(planet => `
            <div style="display: flex; align-items: center; justify-content: space-between; font-size: 14px; padding: 4px 0;">
              <span style="display: flex; align-items: center; gap: 8px;">
                <span style="color: ${planet.color};" aria-hidden="true">${planet.symbol}</span>
                <span style="color: #e2e8f0;">${planet.planet}</span>
              </span>
              <span style="color: #94a3b8;">${planet.degree}° ${planet.sign}</span>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }
  
  attachEventListeners() {
    const trigger = this.container.querySelector('.lunar-dropdown-trigger');
    const dropdown = this.container.querySelector('.lunar-dropdown-content');
    const chevron = this.container.querySelector('.chevron-icon');
    
    // Toggle dropdown
    trigger.addEventListener('click', () => {
      this.isOpen = !this.isOpen;
      dropdown.style.display = this.isOpen ? 'block' : 'none';
      chevron.style.transform = this.isOpen ? 'rotate(180deg)' : 'rotate(0deg)';
      trigger.setAttribute('aria-expanded', this.isOpen);
      
      if (this.isOpen) {
        this.renderUpcomingPhaseIcons();
      }
    });
    
    // Close on click outside
    document.addEventListener('click', (e) => {
      if (!this.container.contains(e.target) && this.isOpen) {
        this.isOpen = false;
        dropdown.style.display = 'none';
        chevron.style.transform = 'rotate(0deg)';
        trigger.setAttribute('aria-expanded', 'false');
      }
    });
    
    // Keyboard navigation
    trigger.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.isOpen) {
        this.isOpen = false;
        dropdown.style.display = 'none';
        chevron.style.transform = 'rotate(0deg)';
        trigger.setAttribute('aria-expanded', 'false');
        trigger.focus();
      } else if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        trigger.click();
      }
    });
    
    // Toggle planetary positions
    const toggleBtn = this.container.querySelector('.toggle-planets-btn');
    const planetsDiv = this.container.querySelector('.planetary-positions');
    
    toggleBtn.addEventListener('click', () => {
      this.showAllPlanets = !this.showAllPlanets;
      planetsDiv.style.display = this.showAllPlanets ? 'block' : 'none';
      toggleBtn.textContent = this.showAllPlanets ? '▼ Planetary Positions' : '▶ Planetary Positions';
      toggleBtn.setAttribute('aria-expanded', this.showAllPlanets);
    });
    
    // Hover effects
    trigger.addEventListener('mouseenter', () => {
      trigger.style.borderColor = 'rgba(0, 245, 255, 0.5)';
    });
    trigger.addEventListener('mouseleave', () => {
      trigger.style.borderColor = 'rgba(51, 65, 85, 0.3)';
    });
    
    toggleBtn.addEventListener('mouseenter', () => {
      toggleBtn.style.color = '#ff00ff';
    });
    toggleBtn.addEventListener('mouseleave', () => {
      toggleBtn.style.color = '#00f5ff';
    });
  }
  
  renderUpcomingPhaseIcons() {
    const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
    
    this.upcomingPhases.forEach((phase, index) => {
      const iconContainer = this.container.querySelector(`.upcoming-phase-icon-${index}`);
      if (iconContainer) {
        const icon = createMoonIcon(phase.phase, this.planetaryHour.color, zodiacColor, 20);
        iconContainer.innerHTML = '';
        iconContainer.appendChild(icon);
      }
    });
    
    // Also update the main phase icon in dropdown
    const mainPhaseIcon = this.container.querySelector('.moon-phase-icon');
    if (mainPhaseIcon) {
      const icon = createMoonIcon(this.moonPhase.phase, this.planetaryHour.color, zodiacColor, 32);
      mainPhaseIcon.innerHTML = '';
      mainPhaseIcon.appendChild(icon);
    }
  }
  
  updateTriggerButton() {
    const trigger = this.container.querySelector('.lunar-dropdown-trigger');
    const lunarText = this.container.querySelector('.lunar-text');
    const iconContainer = this.container.querySelector('.moon-icon-container');
    
    if (trigger && this.moonPhase && this.planetaryHour) {
      trigger.setAttribute('aria-label', 
        `Lunar information: ${this.moonPhase.name} ${this.moonPhase.percentage}%, ${this.planetaryHour.planet} hour, ${this.zodiacSign}. Press Enter to expand.`
      );
      
      if (lunarText) {
        lunarText.textContent = `${this.moonPhase.name} ${this.moonPhase.percentage}%`;
      }
      
      if (iconContainer) {
        const zodiacColor = ZODIAC_COLORS[this.zodiacSign] || '#00f5ff';
        const icon = createMoonIcon(this.moonPhase.phase, this.planetaryHour.color, zodiacColor, 24);
        iconContainer.innerHTML = '';
        iconContainer.appendChild(icon);
      }
    }
  }
}

// Export initialization function
export function initLunarDropdown(containerId = 'lunarDropdownContainer') {
  return new LunarDropdown(containerId);
}

