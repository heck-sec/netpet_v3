"use client"

import type React from "react"

import { useState, useEffect, useRef } from "react"
import { ChevronDown } from "lucide-react"
import { MoonIcon } from "./moon-icon"
import {
  getMoonPhase,
  getUpcomingMoonPhases,
  getPlanetaryHour,
  fetchPlanetaryHourAPI, // Added API import
  getCurrentZodiacSign,
  getPlanetaryPositions,
  ZODIAC_COLORS,
  type MoonPhase,
  type PlanetaryHour,
  type PlanetPosition,
} from "@/lib/lunar-utils"

export function LunarDropdown() {
  const [isOpen, setIsOpen] = useState(false)
  const [moonPhase, setMoonPhase] = useState<MoonPhase | null>(null)
  const [planetaryHour, setPlanetaryHour] = useState<PlanetaryHour | null>(null)
  const [zodiacSign, setZodiacSign] = useState<string>("")
  const [planetPositions, setPlanetPositions] = useState<PlanetPosition[]>([])
  const [upcomingPhases, setUpcomingPhases] = useState<MoonPhase[]>([])
  const [showAllPlanets, setShowAllPlanets] = useState(false)

  const dropdownRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)

  // Initialize data
  useEffect(() => {
    const updateData = async () => {
      setMoonPhase(getMoonPhase())
      setZodiacSign(getCurrentZodiacSign())
      setPlanetPositions(getPlanetaryPositions())
      setUpcomingPhases(getUpcomingMoonPhases())
      
      // Use Houston coordinates (privacy-safe default)
      const apiHour = await fetchPlanetaryHourAPI(29.7601, -95.3701)
      setPlanetaryHour(apiHour || getPlanetaryHour())
    }

    updateData()
    const interval = setInterval(updateData, 60000)
    return () => clearInterval(interval)
  }, [])

  // Handle click outside to close dropdown
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false)
      }
    }

    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside)
    }

    return () => {
      document.removeEventListener("mousedown", handleClickOutside)
    }
  }, [isOpen])

  // Keyboard navigation
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      setIsOpen(false)
      buttonRef.current?.focus()
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault()
      setIsOpen(!isOpen)
    }
  }

  if (!moonPhase || !planetaryHour) return null

  const zodiacColor = ZODIAC_COLORS[zodiacSign] || "#00f5ff"

  return (
    <div className="relative" ref={dropdownRef}>
      {/* Trigger Button */}
      <button
        ref={buttonRef}
        onClick={() => setIsOpen(!isOpen)}
        onKeyDown={handleKeyDown}
        className="flex items-center gap-2 px-3 py-2 rounded-lg bg-[#0f172a]/60 border border-[#334155]/30 hover:border-[#00f5ff]/50 transition-all focus:outline-none focus:ring-2 focus:ring-[#00f5ff]/50 focus:ring-offset-2 focus:ring-offset-[#0a0e1a]"
        aria-label={`Lunar information: ${moonPhase.name} ${moonPhase.percentage}%, ${planetaryHour.planet} hour, ${zodiacSign}. Press Enter to expand.`}
        aria-expanded={isOpen}
        aria-haspopup="true"
      >
        <MoonIcon phase={moonPhase.phase} planetColor={planetaryHour.color} zodiacColor={zodiacColor} size={24} />
        <span className="text-sm text-[#94a3b8] hidden sm:inline">
          {moonPhase.name} {moonPhase.percentage}%
        </span>
        <ChevronDown
          className={`w-4 h-4 text-[#94a3b8] transition-transform ${isOpen ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>

      {/* Dropdown Content */}
      {isOpen && (
        <div
          className="absolute top-full right-0 mt-2 w-80 bg-[#0a0e1a]/95 backdrop-blur-sm border border-[#00f5ff]/30 rounded-lg shadow-xl z-50 overflow-hidden"
          role="dialog"
          aria-label="Lunar and planetary information"
        >
          {/* Moon Phase Section */}
          <div className="p-4 border-b border-[#334155]/30">
            <h3 className="text-sm font-bold text-[#00f5ff] mb-3 flex items-center gap-2">
              <span aria-hidden="true">🌙</span>
              <span>MOON PHASE</span>
            </h3>
            <div className="flex items-center gap-3 mb-3">
              <MoonIcon phase={moonPhase.phase} planetColor={planetaryHour.color} zodiacColor={zodiacColor} size={32} />
              <div>
                <p className="text-base font-bold text-[#e2e8f0]">{moonPhase.name}</p>
                <p className="text-sm text-[#94a3b8]">{moonPhase.percentage}% illuminated</p>
              </div>
            </div>

            {/* Upcoming Phases Scroller */}
            <div className="overflow-x-auto scrollbar-thin scrollbar-thumb-[#334155] scrollbar-track-transparent">
              <div className="flex gap-2 pb-2">
                {upcomingPhases.map((phase, index) => (
                  <div
                    key={index}
                    className={`flex-shrink-0 p-2 rounded border ${
                      phase.name === moonPhase.name ? "border-[#00f5ff] bg-[#00f5ff]/10" : "border-[#334155]/30"
                    }`}
                  >
                    <MoonIcon
                      phase={phase.phase}
                      planetColor={planetaryHour.color}
                      zodiacColor={zodiacColor}
                      size={20}
                    />
                    <p className="text-xs text-[#94a3b8] mt-1 whitespace-nowrap">{phase.name}</p>
                    {phase.nextDate && (
                      <p className="text-xs text-[#64748b]">
                        {phase.nextDate.toLocaleDateString("en-US", { month: "short", day: "numeric" })}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Planetary Hour Section */}
          <div className="p-4 border-b border-[#334155]/30">
            <h3 className="text-sm font-bold text-[#ff00ff] mb-2 flex items-center gap-2">
              <span aria-hidden="true">⏰</span>
              <span>PLANETARY HOUR</span>
            </h3>
            <div className="flex items-center gap-3">
              <div
                className="w-3 h-3 rounded-full"
                style={{ backgroundColor: planetaryHour.color, boxShadow: `0 0 8px ${planetaryHour.color}` }}
                aria-hidden="true"
              />
              <div>
                <p className="text-base font-bold text-[#e2e8f0]">
                  {planetaryHour.symbol} {planetaryHour.planet} Hour
                </p>
                <p className="text-sm text-[#94a3b8]">
                  {planetaryHour.startTime.toLocaleTimeString("en-US", {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: false,
                  })}{" "}
                  -{" "}
                  {planetaryHour.endTime.toLocaleTimeString("en-US", {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: false,
                  })}{" "}
                  UTC
                </p>
              </div>
            </div>
          </div>

          {/* Zodiac Section */}
          <div className="p-4">
            <h3 className="text-sm font-bold text-[#00ff00] mb-2 flex items-center gap-2">
              <span aria-hidden="true">♈</span>
              <span>ZODIAC POSITIONS</span>
            </h3>
            <div className="mb-3">
              <p className="text-base font-bold text-[#e2e8f0]" style={{ color: zodiacColor }}>
                Current Sign: {zodiacSign}
              </p>
            </div>

            {/* Planetary Positions */}
            <button
              onClick={() => setShowAllPlanets(!showAllPlanets)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault()
                  setShowAllPlanets(!showAllPlanets)
                }
              }}
              className="text-sm text-[#00f5ff] hover:text-[#ff00ff] transition-colors mb-2 focus:outline-none focus:ring-2 focus:ring-[#00f5ff]/50 rounded px-2 py-1"
              aria-expanded={showAllPlanets}
            >
              {showAllPlanets ? "▼" : "▶"} Planetary Positions
            </button>

            {showAllPlanets && (
              <div className="space-y-1 max-h-48 overflow-y-auto scrollbar-thin scrollbar-thumb-[#334155] scrollbar-track-transparent">
                {planetPositions.map((planet) => (
                  <div key={planet.planet} className="flex items-center justify-between text-sm py-1">
                    <span className="flex items-center gap-2">
                      <span style={{ color: planet.color }} aria-hidden="true">
                        {planet.symbol}
                      </span>
                      <span className="text-[#e2e8f0]">{planet.planet}</span>
                    </span>
                    <span className="text-[#94a3b8]">
                      {planet.degree}° {planet.sign}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
