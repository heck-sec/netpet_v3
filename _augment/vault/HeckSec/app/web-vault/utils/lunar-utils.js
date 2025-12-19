// Lunar and planetary calculation utilities

/**
 * @typedef {Object} MoonPhase
 * @property {string} name
 * @property {number} percentage
 * @property {number} illumination
 * @property {number} phase - 0-1
 * @property {Date} [nextDate]
 */

/**
 * @typedef {Object} PlanetaryHour
 * @property {string} planet
 * @property {string} symbol
 * @property {string} color
 * @property {Date} startTime
 * @property {Date} endTime
 */

/**
 * @typedef {Object} PlanetPosition
 * @property {string} planet
 * @property {string} symbol
 * @property {string} sign
 * @property {number} degree
 * @property {string} color
 */

// Planetary colors
export const PLANET_COLORS = {
  Sun: "#ffd700",
  Moon: "#c0c0ff",
  Mercury: "#ff6b35",
  Venus: "#ff00ff",
  Mars: "#ff3333",
  Jupiter: "#9d4edd",
  Saturn: "#4361ee",
  Uranus: "#00f5ff",
  Neptune: "#00ffaa",
  Pluto: "#7209b7",
};

// Zodiac colors
export const ZODIAC_COLORS = {
  Aries: "#ff4757",
  Taurus: "#26de81",
  Gemini: "#fed330",
  Cancer: "#45aaf2",
  Leo: "#ffa502",
  Virgo: "#7bed9f",
  Libra: "#ff6b81",
  Scorpio: "#ee5a6f",
  Sagittarius: "#a29bfe",
  Capricorn: "#4bcffa",
  Aquarius: "#00d2d3",
  Pisces: "#c7b8ea",
};

const PLANET_SYMBOLS = {
  Sun: "☉",
  Moon: "☾",
  Mars: "♂",
  Mercury: "☿",
  Jupiter: "♃",
  Venus: "♀",
  Saturn: "♄",
};

/**
 * Calculate current moon phase
 * @returns {MoonPhase}
 */
export function getMoonPhase() {
  const now = new Date();
  const year = now.getFullYear();
  const month = now.getMonth() + 1;
  const day = now.getDate();

  // Calculate Julian date
  const a = Math.floor((14 - month) / 12);
  const y = year + 4800 - a;
  const m = month + 12 * a - 3;
  const jd =
    day +
    Math.floor((153 * m + 2) / 5) +
    365 * y +
    Math.floor(y / 4) -
    Math.floor(y / 100) +
    Math.floor(y / 400) -
    32045;

  // Calculate moon phase (0 = new moon, 0.5 = full moon, 1 = new moon)
  const phase = ((jd - 2451550.1) / 29.530588853) % 1;
  const illumination = (1 - Math.cos(phase * 2 * Math.PI)) / 2;

  // Determine phase name
  let name = "";
  if (phase < 0.0625 || phase >= 0.9375) name = "New Moon";
  else if (phase < 0.1875) name = "Waxing Crescent";
  else if (phase < 0.3125) name = "First Quarter";
  else if (phase < 0.4375) name = "Waxing Gibbous";
  else if (phase < 0.5625) name = "Full Moon";
  else if (phase < 0.6875) name = "Waning Gibbous";
  else if (phase < 0.8125) name = "Last Quarter";
  else name = "Waning Crescent";

  return {
    name,
    percentage: Math.round(illumination * 100),
    illumination,
    phase,
  };
}

/**
 * Get all 8 moon phases with approximate dates
 * @returns {MoonPhase[]}
 */
export function getUpcomingMoonPhases() {
  const phases = [
    "New Moon",
    "Waxing Crescent",
    "First Quarter",
    "Waxing Gibbous",
    "Full Moon",
    "Waning Gibbous",
    "Last Quarter",
    "Waning Crescent",
  ];

  const now = new Date();
  const currentPhase = getMoonPhase();

  return phases.map((name, index) => {
    const phaseValue = index / 8;
    const daysUntil = ((phaseValue - currentPhase.phase + 1) % 1) * 29.53;
    const nextDate = new Date(now.getTime() + daysUntil * 24 * 60 * 60 * 1000);

    return {
      name,
      percentage: Math.round(((1 - Math.cos(phaseValue * 2 * Math.PI * 8)) / 2) * 100),
      illumination: (1 - Math.cos(phaseValue * 2 * Math.PI * 8)) / 2,
      phase: phaseValue,
      nextDate,
    };
  });
}

/**
 * Get current planetary hour using traditional Chaldean order
 * @returns {PlanetaryHour}
 */
export function getPlanetaryHour() {
  const now = new Date();
  const hour = now.getUTCHours();
  const dayOfWeek = now.getUTCDay();
  
  // Traditional Chaldean order
  const chaldeanOrder = ["Saturn", "Jupiter", "Mars", "Sun", "Venus", "Mercury", "Moon"];
  
  // Each day starts with its ruler
  const dayRulers = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"];
  const dayRuler = dayRulers[dayOfWeek];
  
  // Find starting position in Chaldean order
  const dayStart = chaldeanOrder.indexOf(dayRuler);
  
  // Calculate which planetary hour we're in (0-23)
  const planetIndex = (dayStart + hour) % 7;
  const planet = chaldeanOrder[planetIndex];
  
  const startTime = new Date(now);
  startTime.setUTCMinutes(0, 0, 0);
  
  const endTime = new Date(startTime);
  endTime.setUTCHours(endTime.getUTCHours() + 1);
  
  return {
    planet,
    symbol: PLANET_SYMBOLS[planet],
    color: PLANET_COLORS[planet],
    startTime,
    endTime,
  };
}

/**
 * Fetch planetary hour from API with location coordinates
 * @param {number} [lat=29.7601] - Latitude
 * @param {number} [lng=-95.3701] - Longitude
 * @returns {Promise<PlanetaryHour|null>}
 */
export async function fetchPlanetaryHourAPI(lat = 29.7601, lng = -95.3701) {
  try {
    const today = new Date().toISOString().split("T")[0];
    const apiUrl = `http://www.planetaryhoursapi.com/api/${today}/${lat},${lng}`;
    const proxyUrl = `https://corsproxy.io/?${encodeURIComponent(apiUrl)}`;
    
    console.log('[PlanetaryHours] Using coords:', lat, lng);
    console.log('[PlanetaryHours] Fetching:', apiUrl);
    
    const res = await fetch(proxyUrl, {
      method: 'GET',
      headers: { 'Accept': 'application/json' }
    });
    
    if (!res.ok) {
      console.error('[PlanetaryHours] API returned', res.status);
      return null;
    }
    
    const data = await res.json();
    
    if (!data.Response) {
      console.error('[PlanetaryHours] Invalid response format');
      return null;
    }
    
    // Get timezone offset from API response
    const timezoneOffset = data.Response.General.TimezoneOffset || 0;
    
    const now = new Date();
    let currentHour = null;
    
    // Helper to parse time string with timezone adjustment
    const parseTime = (timeStr) => {
      const [hours, minutes, seconds] = timeStr.split(':').map(Number);
      const date = new Date(now);
      date.setUTCHours(hours, minutes, seconds || 0, 0);
      return date;
    };
    
    // Check Solar Hours (daytime)
    if (data.Response.SolarHours) {
      for (const key in data.Response.SolarHours) {
        const hour = data.Response.SolarHours[key];
        const start = parseTime(hour.Start);
        const end = parseTime(hour.End);
        
        if (now >= start && now < end) {
          currentHour = hour;
          console.log('[PlanetaryHours] Found in SolarHours:', hour);
          break;
        }
      }
    }
    
    // Check Lunar Hours (nighttime) if not found in solar
    if (!currentHour && data.Response.LunarHours) {
      for (const key in data.Response.LunarHours) {
        const hour = data.Response.LunarHours[key];
        let start = parseTime(hour.Start);
        let end = parseTime(hour.End);
        
        // Handle midnight crossing
        if (end < start) {
          end = new Date(end.getTime() + 24 * 60 * 60 * 1000);
        }
        
        if (now >= start && now < end) {
          currentHour = hour;
          console.log('[PlanetaryHours] Found in LunarHours:', hour);
          break;
        }
      }
    }
    
    if (!currentHour) {
      console.error('[PlanetaryHours] No current hour found for time:', now.toISOString());
      return null;
    }
    
    const startTime = parseTime(currentHour.Start);
    let endTime = parseTime(currentHour.End);
    
    // Handle midnight crossing for display
    if (endTime < startTime) {
      endTime = new Date(endTime.getTime() + 24 * 60 * 60 * 1000);
    }
    
    return {
      planet: currentHour.Ruler,
      symbol: PLANET_SYMBOLS[currentHour.Ruler] || "⭐",
      color: PLANET_COLORS[currentHour.Ruler] || "#00f5ff",
      startTime,
      endTime,
    };
  } catch (err) {
    console.error('[PlanetaryHours] Error:', err);
    return null;
  }
}

/**
 * Get current zodiac sign (simplified - based on date)
 * @returns {string}
 */
export function getCurrentZodiacSign() {
  const now = new Date();
  const month = now.getMonth() + 1;
  const day = now.getDate();

  if ((month === 3 && day >= 21) || (month === 4 && day <= 19)) return "Aries";
  if ((month === 4 && day >= 20) || (month === 5 && day <= 20)) return "Taurus";
  if ((month === 5 && day >= 21) || (month === 6 && day <= 20)) return "Gemini";
  if ((month === 6 && day >= 21) || (month === 7 && day <= 22)) return "Cancer";
  if ((month === 7 && day >= 23) || (month === 8 && day <= 22)) return "Leo";
  if ((month === 8 && day >= 23) || (month === 9 && day <= 22)) return "Virgo";
  if ((month === 9 && day >= 23) || (month === 10 && day <= 22)) return "Libra";
  if ((month === 10 && day >= 23) || (month === 11 && day <= 21)) return "Scorpio";
  if ((month === 11 && day >= 22) || (month === 12 && day <= 21)) return "Sagittarius";
  if ((month === 12 && day >= 22) || (month === 1 && day <= 19)) return "Capricorn";
  if ((month === 1 && day >= 20) || (month === 2 && day <= 18)) return "Aquarius";
  return "Pisces";
}

/**
 * Get planetary positions (mock data for now)
 * @returns {PlanetPosition[]}
 */
export function getPlanetaryPositions() {
  const currentSign = getCurrentZodiacSign();

  const symbols = {
    Sun: "☉",
    Moon: "☾",
    Mercury: "☿",
    Venus: "♀",
    Mars: "♂",
    Jupiter: "♃",
    Saturn: "♄",
    Uranus: "♅",
    Neptune: "♆",
    Pluto: "♇",
  };

  // Mock positions - in production, fetch from astronomy API
  return [
    { planet: "Sun", symbol: symbols.Sun, sign: currentSign, degree: 27, color: PLANET_COLORS.Sun },
    { planet: "Moon", symbol: symbols.Moon, sign: currentSign, degree: 22, color: PLANET_COLORS.Moon },
    { planet: "Mercury", symbol: symbols.Mercury, sign: "Scorpio", degree: 20, color: PLANET_COLORS.Mercury },
    { planet: "Venus", symbol: symbols.Venus, sign: currentSign, degree: 8, color: PLANET_COLORS.Venus },
    { planet: "Mars", symbol: symbols.Mars, sign: "Scorpio", degree: 19, color: PLANET_COLORS.Mars },
    { planet: "Jupiter", symbol: symbols.Jupiter, sign: "Gemini", degree: 24, color: PLANET_COLORS.Jupiter },
    { planet: "Saturn", symbol: symbols.Saturn, sign: "Pisces", degree: 26, color: PLANET_COLORS.Saturn },
    { planet: "Uranus", symbol: symbols.Uranus, sign: "Gemini", degree: 0, color: PLANET_COLORS.Uranus },
    { planet: "Neptune", symbol: symbols.Neptune, sign: "Aries", degree: 0, color: PLANET_COLORS.Neptune },
    { planet: "Pluto", symbol: symbols.Pluto, sign: "Aquarius", degree: 1, color: PLANET_COLORS.Pluto },
  ];
}

// For non-module usage (browser script tag)
if (typeof window !== 'undefined') {
  window.LunarUtils = {
    PLANET_COLORS,
    ZODIAC_COLORS,
    getMoonPhase,
    getUpcomingMoonPhases,
    getPlanetaryHour,
    fetchPlanetaryHourAPI,
    getCurrentZodiacSign,
    getPlanetaryPositions,
  };
}