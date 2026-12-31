# NexScholar brand and design system

**Research Beyond Limits.** Your Intelligent Research Partner.

NexScholar should feel intelligent, academic and trustworthy: white space, navy structure, blue for action, and a little gold for what is premium.

## Where things live

| What | Where |
|---|---|
| Tokens: colour, type, shape, spacing, both themes | `app/tokens.css` |
| Token names mapped to Tailwind classes | `app/globals.css` |
| Components | `components/ui/` |
| Logo as a component | `components/ui/logo.tsx` |
| Logo files | `public/brand/`, built by `scripts/build-brand.py` and `scripts/build-brand-png.mjs` |

Change a value in `app/tokens.css` and every page follows. Do not write hex values in components. Padding, margins and gaps are multiples of `--space-unit`.

`app/tokens.test.ts` checks the exact palette, and the contrast of 28 text pairs and nine outlines in both themes.

## Palette

| Colour | Hex | Used for |
|---|---|---|
| Midnight Navy | `#101D35` | Hero, footer, premium panels, dark theme background |
| Deep Navy | `#172B4D` | Site header, sidebar, dark theme cards |
| Royal Blue | `#2463EB` | Primary buttons, links, active navigation |
| Electric Blue | `#4F83FF` | Focus rings, primary actions in the dark theme |
| Champagne Gold | `#E6C77A` | Premium indicators and the gold node in the logo |
| Soft Gold | `#F5EBD0` | Background of premium badges |
| Pure White | `#FFFFFF` | Cards and other surfaces |
| Cloud White | `#F7F9FC` | Page background |
| Slate Grey | `#64748B` | Base for secondary text |
| Dark Text | `#1E293B` | Main text |
| Border Grey | `#E2E8F0` | Borders |
| Success, Warning, Error | `#16A34A`, `#F59E0B`, `#DC2626` | Status fills, borders and icons |

Balance: about 55% white and Cloud White, 25% navy, 15% blue, 5% gold.

### Where the exact colours are adjusted

Some brand colours are too light to read as small text, so these tokens are darker or lighter relatives. The target is WCAG 2.2 AA: 4.5:1 for text, 3:1 for field outlines and focus rings.

| Token | Reason |
|---|---|
| `gold-text`, `success-text`, `warning-text`, `destructive-text` | The exact colours are for fills and borders. Use the `-text` token for words and small icons |
| `muted-foreground` | Slate Grey, slightly darker so that it also passes on tinted surfaces |
| `input` | Field outlines. Border Grey is too faint to show where a field is |
| `primary-foreground` in the dark theme | Midnight Navy on Electric Blue. White reaches only 3.5:1 |

## Type

| Use | Face | Class |
|---|---|---|
| Interface and body | Inter | `font-sans` (default) |
| Headings | Manrope Bold | `font-heading font-bold`; `h1` to `h3` get the face automatically |
| Chapters, reports, quoted research text | Source Sans 3 | `font-document`, or `prose-document` for long text (18 px, line height 1.7, 70 characters) |

Fonts are bundled from npm. Nothing is requested from another site.

## Logo

An N drawn as a small research network. Three nodes are joined, and the gold one lies beyond the frame.

| File | Use |
|---|---|
| `logo-horizontal-on-light.svg`, `logo-horizontal-on-dark.svg` | Main logo |
| `logo-tagline-on-light.svg`, `logo-tagline-on-dark.svg` | Main logo with the tagline, from 160 px wide |
| `icon-on-light.svg`, `icon-on-dark.svg` | Compact mark |
| `app-icon.svg`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png` | Mobile and installed app |
| `social-card.svg` | Link previews (PNG in `app/opengraph-image.png`) |
| `app/icon.svg`, `app/favicon.ico`, `app/apple-icon.png` | Browser and home screen icons |

Keep clear space of one node around the logo, and use the mark alone below 100 px. Do not recolour the gold node, add effects or stretch it.

## Components

- **Buttons.** Height and corners come from the `--button-*` tokens. `default` is the one main action of a view. `outline` and `ghost` are secondary. `gold` is only for buying or managing Premium.
- **Badges.** `gold` marks Premium. `success`, `warning` and `destructive` always carry words, so colour is never the only signal.
- **Cards.** White, Border Grey line, `shadow-card`, radius 10 px.
- **Sidebar.** `bg-sidebar`; the active item is `bg-sidebar-primary text-sidebar-primary-foreground`, hover is `bg-sidebar-accent`.
- **Premium panel.** `bg-navy text-navy-foreground border-t-4 border-gold`.
- **Deleting.** The button that opens the question is quiet red text (`danger`). Only the button that does it is solid red, and the dialog starts on the safe answer.
- **Dialogs.** `Modal` starts on the first field, not on Close.
- **Exports.** `ExportMenu`: one button, the formats in its menu.
- **Page states.** Give a page's main `Load` the `page` prop, so that the heading and the way back stay while it loads or fails. `PageHeader` names the browser tab.
- **Links in text** are underlined, so that colour is not the only sign.
- **Forms.** Use `Field`. It ties the label, hint and error to the control.
- **Charts.** `chart-1` to `chart-5`, in that order.
- **Motion.** Short fades only. `prefers-reduced-motion` turns them off.

## Themes

The theme follows the device until the person chooses one. Both themes use the same token names, so a component needs no theme-specific colour.
