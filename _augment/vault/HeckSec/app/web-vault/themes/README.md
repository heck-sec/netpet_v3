# HeckSec Theme Creation Guide

## Overview

HeckSec 2.0 supports custom themes that can completely transform the look and feel of the vault interface. Themes are defined as JSON files that specify colors, effects, and metadata.

## Quick Start

1. **Download the template**: Use `TEMPLATE.json` as your starting point
2. **Edit colors**: Change hex color codes to your preference
3. **Configure effects**: Enable/disable glow, scanlines, and animations
4. **Save with new name**: e.g., `my-awesome-theme.json`
5. **Import in vault**: Use the Theme tab → Import Theme button

## Theme Structure

```json
{
  "name": "Theme Name",
  "description": "Brief description of your theme",
  "author": "Your Name",
  "version": "2.0",
  "colors": {
    "bg-primary": "#000000",
    "bg-secondary": "#111111",
    "bg-tertiary": "#0a0a0a",
    "accent-primary": "#00ff00",
    "accent-secondary": "#00aa00",
    "accent-danger": "#ff0000",
    "text-primary": "#ffffff",
    "text-secondary": "#cccccc",
    "text-accent": "#00ff00",
    "border-color": "#00ff00"
  },
  "effects": {
    "glow": true,
    "scanlines": true,
    "animations": true
  }
}
```

## Color Properties

### Background Colors

- **bg-primary**: Main background color (body, main container)
- **bg-secondary**: Secondary background (modals, cards, containers)
- **bg-tertiary**: Tertiary background (inputs, text areas, nested elements)

### Accent Colors

- **accent-primary**: Primary accent (buttons, active states, highlights)
- **accent-secondary**: Secondary accent (hover states, gradients)
- **accent-danger**: Danger/warning color (delete buttons, errors, alerts)

### Text Colors

- **text-primary**: Primary text color (main content, headings)
- **text-secondary**: Secondary text color (labels, hints, metadata)
- **text-accent**: Accent text color (links, highlighted text, special elements)

### Border Colors

- **border-color**: Border and outline color (containers, inputs, dividers)

## Effects

### Glow
- **Type**: Boolean (true/false)
- **Effect**: Adds glowing box-shadow effects to borders and accents
- **Best for**: Cyberpunk, neon, futuristic themes

### Scanlines
- **Type**: Boolean (true/false)
- **Effect**: Adds animated horizontal scanline overlay
- **Best for**: Retro terminal, CRT monitor aesthetics

### Animations
- **Type**: Boolean (true/false)
- **Effect**: Enables all CSS animations (pulse, flicker, glitch)
- **Best for**: Dynamic, interactive themes

## Color Palette Tips

### Cyberpunk / Neon
```json
{
  "bg-primary": "#0a0e27",
  "accent-primary": "#00ff9f",
  "accent-secondary": "#00d4ff",
  "text-primary": "#e0e0e0"
}
```

### Matrix / Terminal
```json
{
  "bg-primary": "#000000",
  "accent-primary": "#00ff41",
  "accent-secondary": "#00aa2b",
  "text-primary": "#00ff41"
}
```

### Stealth / Minimal
```json
{
  "bg-primary": "#1a1a1a",
  "accent-primary": "#666666",
  "accent-secondary": "#888888",
  "text-primary": "#cccccc"
}
```

### Neon Night / Purple
```json
{
  "bg-primary": "#0f0520",
  "accent-primary": "#ff00ff",
  "accent-secondary": "#ff00aa",
  "text-primary": "#e0d0ff"
}
```

### Warm / Orange
```json
{
  "bg-primary": "#1a0f00",
  "accent-primary": "#ff6600",
  "accent-secondary": "#ff9933",
  "text-primary": "#ffe0cc"
}
```

### Cool / Blue
```json
{
  "bg-primary": "#000a1a",
  "accent-primary": "#0099ff",
  "accent-secondary": "#00ccff",
  "text-primary": "#cce5ff"
}
```

## Testing Your Theme

1. **Use the color picker**: In the Theme tab, use color pickers to preview changes live
2. **Export current state**: Export your work-in-progress to save it
3. **Test in different modes**: Check how it looks in normal and stealth mode
4. **Test with content**: Make sure text is readable and buttons are visible

## Sharing Themes

### File Naming
- Use lowercase with hyphens: `my-theme-name.json`
- Be descriptive: `cyberpunk-blue.json` not `theme1.json`

### Metadata
- **name**: Short, memorable name (e.g., "Neon Night")
- **description**: Brief description of the aesthetic
- **author**: Your name or handle
- **version**: Use "2.0" for HeckSec 2.0 compatibility

### Distribution
- Share your `.json` file directly
- Users can import it via Theme tab → Import Theme
- Consider creating a preview screenshot

## Advanced Customization

### Calculated Colors

The vault automatically calculates glow and shadow colors based on your accent colors:

```javascript
// Glow color (30% opacity)
--border-glow: rgba(R, G, B, 0.3)

// Shadow color (20% opacity)
--shadow-color: rgba(R, G, B, 0.2)
```

### CSS Variables

All theme colors are applied as CSS custom properties:

```css
:root {
  --bg-primary: #0a0e27;
  --accent-primary: #00ff9f;
  /* ... etc */
}
```

You can override these in custom CSS if needed.

## Troubleshooting

### Colors not applying
- Check that all hex codes are valid (#RRGGBB format)
- Ensure JSON is valid (use a JSON validator)
- Try re-importing the theme

### Text not readable
- Increase contrast between text and background colors
- Use lighter text on dark backgrounds
- Test with actual content, not just empty screens

### Effects not working
- Check that effects are set to `true` (boolean, not string)
- Some effects may be disabled in stealth mode
- Refresh the page after importing

## Examples

### Example 1: Retro Amber Terminal
```json
{
  "name": "Retro Amber",
  "colors": {
    "bg-primary": "#000000",
    "bg-secondary": "#0a0500",
    "bg-tertiary": "#050200",
    "accent-primary": "#ffb000",
    "accent-secondary": "#ff8800",
    "accent-danger": "#ff0000",
    "text-primary": "#ffb000",
    "text-secondary": "#cc8800",
    "text-accent": "#ffcc00",
    "border-color": "#ffb000"
  },
  "effects": {
    "glow": true,
    "scanlines": true,
    "animations": false
  }
}
```

### Example 2: Hacker Green
```json
{
  "name": "Hacker Green",
  "colors": {
    "bg-primary": "#0a0f0a",
    "bg-secondary": "#0f1a0f",
    "bg-tertiary": "#0a120a",
    "accent-primary": "#00ff00",
    "accent-secondary": "#00cc00",
    "accent-danger": "#ff3333",
    "text-primary": "#ccffcc",
    "text-secondary": "#99cc99",
    "text-accent": "#00ff00",
    "border-color": "#00ff00"
  },
  "effects": {
    "glow": true,
    "scanlines": true,
    "animations": true
  }
}
```

## Resources

- **Color Picker**: Use online tools like [Coolors.co](https://coolors.co) or [Adobe Color](https://color.adobe.com)
- **Contrast Checker**: Ensure readability with [WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/)
- **Inspiration**: Browse [Dribbble](https://dribbble.com) or [Behance](https://behance.net) for UI color schemes

## Support

If you create an awesome theme, consider sharing it with the HeckSec community!

---

**Happy theming! 🎨**

