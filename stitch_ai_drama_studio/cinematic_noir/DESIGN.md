---
name: Cinematic Noir
colors:
  surface: '#111415'
  surface-dim: '#111415'
  surface-bright: '#37393b'
  surface-container-lowest: '#0c0e10'
  surface-container-low: '#1a1c1d'
  surface-container: '#1e2021'
  surface-container-high: '#282a2c'
  surface-container-highest: '#333537'
  on-surface: '#e2e2e4'
  on-surface-variant: '#d6c4af'
  inverse-surface: '#e2e2e4'
  inverse-on-surface: '#2f3132'
  outline: '#9e8e7c'
  outline-variant: '#514535'
  surface-tint: '#ffb952'
  primary: '#ffc981'
  on-primary: '#452b00'
  primary-container: '#f0a93b'
  on-primary-container: '#644000'
  inverse-primary: '#825500'
  secondary: '#d0bcff'
  on-secondary: '#3c0091'
  secondary-container: '#571bc1'
  on-secondary-container: '#c4abff'
  tertiary: '#ffc4c2'
  on-tertiary: '#68000f'
  tertiary-container: '#ff9c99'
  on-tertiary-container: '#94041b'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#ffddb4'
  primary-fixed-dim: '#ffb952'
  on-primary-fixed: '#291800'
  on-primary-fixed-variant: '#633f00'
  secondary-fixed: '#e9ddff'
  secondary-fixed-dim: '#d0bcff'
  on-secondary-fixed: '#23005c'
  on-secondary-fixed-variant: '#5516be'
  tertiary-fixed: '#ffdad8'
  tertiary-fixed-dim: '#ffb3b0'
  on-tertiary-fixed: '#410006'
  on-tertiary-fixed-variant: '#92011a'
  background: '#111415'
  on-background: '#e2e2e4'
  surface-variant: '#333537'
typography:
  display-lg:
    fontFamily: Playfair Display
    fontSize: 48px
    fontWeight: '700'
    lineHeight: 56px
    letterSpacing: -0.02em
  display-md:
    fontFamily: Playfair Display
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
  display-md-mobile:
    fontFamily: Playfair Display
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  title-lg:
    fontFamily: Inter
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-caps:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '700'
    lineHeight: 16px
    letterSpacing: 0.05em
  tabular-nums:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '500'
    lineHeight: 20px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  rail-width: 64px
  top-bar-height: 56px
  gutter: 16px
  margin-desktop: 32px
  margin-mobile: 16px
  stack-gap: 8px
---

## Brand & Style
The design system is engineered for a premium, cinematic creative tool, evoking the atmosphere of a professional film editing suite mixed with the high-stakes energy of modern short-form drama. The aesthetic is "Cinematic Noir"—a dark, focused environment that minimizes interface distractions to make visual content the protagonist.

The style leverages **Minimalism** and **Glassmorphism**, using deep charcoal surfaces, top-lit gradients, and faint film-grain textures to provide tactile depth. The emotional response is one of authority and creative immersion, positioning the user as a "Director" rather than just an operator.

## Colors
The palette is built on a "Deep Space" foundation to ensure maximum contrast for 9:16 video content. 

- **Primary (Amber):** Reserved for high-intent creative actions and primary CTAs. It mimics the glow of classic film lights.
- **AI/Generate (Violet):** Dedicated to generative features, providing a magical, distinct visual marker for AI-driven workflows.
- **Spend/Action (Crimson):** High-visibility red used for currency, spending tokens, or destructive actions.
- **Success (Emerald):** Used sparingly for completed renders and positive status updates.
- **Neutrals:** A range of cool greys maintain hierarchy without introducing hue-clash with user-generated content.

## Typography
This design system employs a sophisticated dual-font strategy. **Playfair Display** provides a literary, editorial feel for titles and storytelling headings, signaling the "premium drama" aspect. **Inter** handles all functional UI, navigation, and data, ensuring high legibility and a systematic feel. 

For financial values or credit/token balances, use `tabular-nums` settings to ensure columns of numbers align perfectly during updates.

## Layout & Spacing
The layout uses a **Fixed-Fluid Hybrid** model. A permanent **Left Rail (64px)** houses global navigation, while the main content area utilizes a fluid grid with a maximum container width of 1440px on desktop.

- **Breakpoints:** Mobile (<768px), Tablet (768px - 1024px), Desktop (>1024px).
- **Mobile Transition:** On mobile, the Left Rail transforms into a bottom navigation bar. Margins shrink from 32px to 16px.
- **Rhythm:** An 8px base grid governs all padding and margins to maintain strict alignment across dense editing panels.

## Elevation & Depth
Hierarchy is established through **Tonal Layering** and **Top-Lit Gradients**. 
- **Base (Level 0):** The deepest layer (#0B0B0F).
- **Surface (Level 1):** Standard panels and sections (#15151C).
- **Elevated (Level 2):** Interaction cards and modals (#1C1C25). 

To simulate a studio environment, elevated elements feature a 1px solid top border (stroke: #FFFFFF with 0.1 opacity) to act as a "rim light," and soft, ambient shadows with a 15% opacity black tint and 20px blur.

## Shapes
The design system uses a consistent **14px (0.875rem)** corner radius for primary cards and content containers. This specific radius balances modern softness with the professional precision of a creative tool. Small components like buttons and chips scale down to 8px or use fully pill-shaped configurations for distinct interactive affordance.

## Components

- **ThumbnailTile9x16:** Must maintain a strict 9:16 aspect ratio. Includes a bottom-aligned scrim for the "Score Bar" and title overlay. Use a shimmer loading effect that mimics a film reel scan line.
- **CastCard:** A vertical portrait variant. Includes a 14px radius. The "Locked Badge" should appear in the top-right corner with a subtle glassmorphic blur background.
- **SpendPill:** A compact component using the Crimson (#E5484D) palette. Used in the Top Bar to show balance. Numbers must use tabular spacing.
- **AIButton:** Uses the Violet gradient. Include a "Sparkle" icon (SVG) as a prefix. On hover, apply a subtle glow effect (box-shadow) using the violet hex.
- **PrimaryButton:** Amber background with black text for maximum "Press" visibility.
- **SegmentedToggle:** Should be dark-on-dark. The selected state uses the Surface color (#15151C) with a hairline border, while the background is the Base color (#0B0B0F).
- **EmptyState:** Large icons/graphics should have a 5% opacity film-grain texture overlay to maintain the cinematic brand language.