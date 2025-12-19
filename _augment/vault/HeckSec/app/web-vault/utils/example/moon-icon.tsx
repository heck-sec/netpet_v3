"use client"

interface MoonIconProps {
  phase: number
  planetColor: string
  zodiacColor: string
  size?: number
  className?: string
}

export function MoonIcon({ phase, planetColor, zodiacColor, size = 24, className = "" }: MoonIconProps) {
  const clipId = `moon-${Math.random().toString(36).substr(2, 9)}`
  const p = phase % 1

  const cx = 12,
    cy = 12,
    r = 10

  // New Moon (dark)
  if (p < 0.0625 || p >= 0.9375) {
    return (
      <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
        <circle cx={cx} cy={cy} r={r} fill="rgba(10, 14, 26, 0.9)" />
        <circle cx={cx} cy={cy} r={r} fill="none" stroke={zodiacColor} strokeWidth="1.5" opacity="0.6" />
      </svg>
    )
  }

  // Full Moon (fully lit)
  if (p >= 0.4375 && p <= 0.5625) {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        className={className}
        style={{ filter: `drop-shadow(0 0 4px ${planetColor}60)` }}
      >
        <circle cx={cx} cy={cy} r={r} fill={planetColor} />
        <circle cx={cx} cy={cy} r={r} fill="none" stroke={zodiacColor} strokeWidth="2" />
      </svg>
    )
  }

  // Waxing phases (light grows from right)
  if (p < 0.5) {
    const progress = (p - 0.0625) / 0.375
    const shadowX = cx - 20 + progress * 20

    return (
      <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
        <defs>
          <clipPath id={clipId}>
            <circle cx={cx} cy={cy} r={r} />
          </clipPath>
        </defs>
        <circle cx={cx} cy={cy} r={r} fill="rgba(10, 14, 26, 0.9)" />
        <circle cx={shadowX + 20} cy={cy} r={r} fill={planetColor} clipPath={`url(#${clipId})`} />
        <circle cx={cx} cy={cy} r={r} fill="none" stroke={zodiacColor} strokeWidth="1.5" />
      </svg>
    )
  }

  // Waning phases (shadow grows from right)
  const progress = (p - 0.5625) / 0.375
  const shadowX = cx + 20 - progress * 20

  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className}>
      <defs>
        <clipPath id={clipId}>
          <circle cx={cx} cy={cy} r={r} />
        </clipPath>
      </defs>
      <circle cx={cx} cy={cy} r={r} fill={planetColor} />
      <circle cx={shadowX - 20} cy={cy} r={r} fill="rgba(10, 14, 26, 0.9)" clipPath={`url(#${clipId})`} />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke={zodiacColor} strokeWidth="1.5" />
    </svg>
  )
}
