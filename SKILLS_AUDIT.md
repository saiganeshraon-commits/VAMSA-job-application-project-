# Skills Audit & Capabilities Assessment
**Project:** Jobly – Next-Generation Job Application & Recruitment Management Platform  
**Environment:** Windows 11, Python 3.13, Node.js 24  
**Date:** November 2026  

---

## 1. Discovered Skills Inventory

An audit of available agent skills across the global path (`C:\Users\Electronics Edge\.agents\skills\`), Antigravity plugins, and project-local directories was conducted:

| Skill | Source | Domain | Status |
|---|---|---|---|
| **unslop** | `heydamir/unslop` (Installed to `.agents/skills/unslop/`) | Anti-slop visual craft, editorial polish, typography, layout rhythm | **Active & Essential** |
| **ui-ux-pro-max** | Global (`.agents/skills/ui-ux-pro-max/`) | Design intelligence, color profiles, accessibility (WCAG), micro-interactions | **Active & Essential** |
| **ui-styling** | Global (`.agents/skills/ui-styling/`) | Design tokens, semantic color mappings, accessible component styling | **Active & Essential** |
| **design-system** | Global (`.agents/skills/design-system/`) | 3-layer token architecture (primitive → semantic → component), scales | **Active & Essential** |
| **brand** | Global (`.agents/skills/brand/`) | Brand voice, visual identity consistency, editorial tone | **Active** |
| **design** | Global (`.agents/skills/design/`) | Typography pairings, visual hierarchy, layout composition | **Active** |
| **hallmark** | Built-in Plugin | Anti-slop constraints (no `transition:all`, tokens over literals, single-accent rule) | **Active & Binding** |
| **visual-engineer** | Built-in Plugin | Editorial architecture, spatial rhythm, pragmatic minimal code | **Active & Binding** |
| **gsap-core** / **gsap-frameworks** | Global (`.agents/skills/gsap-*`) | Complex JavaScript animation sequencing | **Evaluated (Selective/Omitted)** |
| **scroll-site-generator** | Global (`.agents/skills/scroll-site-generator/`) | 3D-feeling scroll-driven cinematic landing pages | **Evaluated (Not Used)** |
| **slides** | Global (`.agents/skills/slides/`) | HTML slide decks / presentations | **Not Used** |
| **banner-design** | Global (`.agents/skills/banner-design/`) | Ad banners and social media promotional graphics | **Not Used** |

---

## 2. Skills Actually Utilized & Contributions

### A. `unslop` (Damir Sokolovsky, CC BY 4.0)
- **Contribution:** Serves as the primary aesthetic guardian. Eliminates generic AI tropes (no purple-to-blue gradients, no arbitrary card-inside-card nesting, no emoji navigation icons, no fake badges or placeholder stats).
- **Enforcement:** Governs the 9-stage design pass:
  1. Strict 4px/8px spatial rhythm.
  2. One neutral ramp (ink/graphite) with a single crisp primary blue accent (`#1D4ED8` / `#253B80`) and an accessible status palette.
  3. Clean SVG line icons with unified 1.5 stroke width.
  4. Concise, human copy without exclamation points, fake social proof, or hyperbolic marketing jargon.
  5. Optical hierarchy via size and color, using tabular numbers (`tabular-nums`) for application IDs and dates.
  6. High-density, purpose-built mobile-first layouts with real bottom-bar navigation and fluid desktop dashboard shells.
  7. Nested border radius arithmetic ($r_{inner} = r_{outer} - padding$).
  8. Discrete, meaningful micro-interactions with reduced-motion media query fallbacks.

### B. `ui-ux-pro-max`
- **Contribution:** Formulated the cohesive design system profile for Jobly. Configured accessible contrast ratios (4.5:1+ for text and active inputs), progressive disclosure for multi-step applications, clear touch targets (min 44px on mobile), and accessible form validation with live feedback and keyboard focus rings.

### C. `ui-styling` & `design-system`
- **Contribution:** Established the CSS variable token structure in `:root` (`--color-bg`, `--color-surface`, `--color-primary`, `--color-primary-hover`, `--color-border`, `--color-text-main`, `--color-text-muted`, `--color-success`, `--color-danger`, `--radius-md`, `--space-*`). Enforces zero literal color leakage across all component sheets.

### D. `brand`
- **Contribution:** Formulated the product identity: **"Jobly"** – Smart, Transparent Recruitment & Application Platform. Clean, modern, enterprise-ready, empowering both high-volume job seekers and talent acquisition teams.

### E. `hallmark` & `visual-engineer` Rules
- **Contribution:** Enforced strict anti-slop floor:
  - Tokens over literals.
  - No layout property animation (`width`/`height`/`top`); animated only `transform` and `opacity`.
  - Zero `transition: all`.
  - Single accent rule: quiet slate/stone scaffolding with selective vibrant blue/indigo focus.
  - Strict viewport hygiene (`overflow-x: clip`, no `100vw`).
  - No emojis as interface icons; handcrafted SVG icons throughout.

---

## 3. Skills Evaluated But Omitted (And Why)

- **`scroll-site-generator`**: Omitted because Jobly is a high-utility, workflow-intensive web application requiring rapid job discovery, responsive forms, and admin data density rather than a promotional parallax video product scroll.
- **`gsap-core` / `gsap-plugins`**: Evaluated for transition animations. In accordance with performance guidelines, standard CSS transitions (150–250ms on `opacity` and `transform`) provide native 60fps performance without external runtime overhead or licensing overhead.
- **`slides` & `banner-design`**: Omitted because their problem domain (slide decks and social marketing banners) does not align with building full-stack web software.

---

## 4. Attribution Notice
As required by the **CC BY 4.0** license of the `unslop` repository:
> **unslop** was created by **Damir Sokolovsky** ([@heydamir](https://x.com/heydamir) / [heydamir.design/unslop](https://heydamir.design/unslop)).  
> Repository: [https://github.com/heydamir/unslop](https://github.com/heydamir/unslop)  
> The methodology, tokens, and design pass principles are utilized in Jobly under the terms of CC BY 4.0.
