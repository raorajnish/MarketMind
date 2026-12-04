# Apple HIG Design Reference — MarketMind AI polish
Distilled from community Apple HIG skill guides (developer.apple.com HIG: Clarity, Deference, Depth).
Applies to the dark mission-control theme. LIGHT theme is already approved — do not change it.

## 1. Dark-mode color maturity (the core fix)
- Base canvas: true black `#000000` → deep grey `#1C1C1E` for secondary surfaces. Our current zinc-950 is close; keep it but kill the neon.
- Accents must be MUTED and desaturated. Apple's dark-mode semantic palette: blue `#0A84FF`, red `#FF453A`, green `#30D158` (used sparingly). Never pure saturated primaries at full brightness for large surfaces.
- Current problem: emerald/cyan at high saturation reads "gamer". Fix: shift success/primary accents toward desaturated teal-sage, info toward muted slate-blue; keep amber warnings but less electric.
- Text: primary `#FFFFFF`, secondary `rgba(235,235,245,0.6)`, tertiary `rgba(235,235,245,0.3)`. Borders/separators: hairlines `rgba(255,255,255,0.08–0.10)` — never bright.
- Hierarchy via weight + size + opacity, not via more colors.

## 2. Materials (Apple glass)
- Translucent layers: `backdrop-blur-xl` + `backdrop-saturate-150`, dark glass `bg-black/60–70`.
- Borders: 1px `rgba(255,255,255,0.08–0.12)` with a subtle lighter top edge (inset highlight) for the lit-glass feel.
- Glass is for ELEVATED surfaces (cards, panels, nav, popovers) — the base canvas stays solid dark.
- Corner radius: `rounded-2xl` (cards) / `rounded-3xl` (modals); pills `rounded-full` for badges/buttons.

## 3. Depth without noise
- Shadows: soft, diffuse, multi-layered — e.g. `0 1px 2px rgba(0,0,0,0.4), 0 12px 32px rgba(0,0,0,0.35)`. Never flat or blocky.
- Hover: gentle lift (`-translate-y-0.5`) + deepened shadow, 200–300ms ease-out. Pressed: dim opacity, not scale.
- Ambient background: extremely subtle radial glows (desaturated teal/slate at <10% opacity), fixed. Atmosphere, not decoration.

## 4. Typography
- System stack first: `-apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, system-ui, sans-serif`; antialiased.
- Headings: tight tracking (`-0.025em`), semibold; body: `-0.01em`; micro-labels/badges: uppercase, `0.05–0.1em` tracking, tertiary color.
- Tabular numbers for stats/timestamps where it aids scanning.

## 5. Restraint checklist (run through before finishing)
- [ ] No fully-saturated neon anywhere in dark mode
- [ ] Every border is a hairline; every shadow is diffuse
- [ ] Text contrast passes on blurred backgrounds
- [ ] Light theme untouched
- [ ] 390px → 1440px intact; build green
