# Design System — Mopane University Hallucination Hunt

Guided by [Impeccable](https://github.com/pbakaus/impeccable) principles: editorial clarity, high WCAG contrast for bright projector demos, intentional typography, OKLCH-harmonized warm neutrals, and zero AI-slop defaults.

## Aesthetic Direction
**Academic Senate Registry & Verification Ledger** — inspired by printed university statutes, legal annotations, and Swiss editorial grids. Cool archival botanical-stone ground (`#eef3f0`), pure white ledger surfaces, deep forest-charcoal ink, and Mopane-leaf forest green primary actions, with crisp hairline rules instead of nested cards, beige cliché creams, or glowing dark-mode gradients.

## Palette (Mopane Botanical-Stone, WCAG AA/AAA Verified)
| Token | Value | Role | Contrast |
|---|---|---|---|
| `--bg` | `#eef3f0` | Page canvas (botanical archival stone) | — |
| `--surface` | `#ffffff` | Primary surface | — |
| `--surface-subtle` | `#e5ede8` | Recessed controls / table headers | — |
| `--ink` | `#111c17` | Primary text | `17.3:1` on `--surface` |
| `--ink-muted` | `#42544b` | Secondary labels & metadata | `8.0:1` on `--surface` |
| `--rule` | `#ccd8d1` | 1px structural hairlines | — |
| `--accent` | `#144d38` | Primary action (Mopane forest green) | `9.8:1` with `#ffffff` |
| `--accent-hover` | `#0e3a2a` | Primary action hover | `12.6:1` with `#ffffff` |
| `--true-ink` / `--true-bg` | `#14532d` / `#e6f5ec` | Supported (`TRUE`) verdict | `8.2:1` |
| `--false-ink` / `--false-bg` | `#991b1b` / `#fdedec` | Hallucinated (`FALSE`) verdict | `6.7:1` |
| `--warn-ink` / `--warn-bg` | `#78350f` / `#fef4de` | Senate Amendment / caution | `7.6:1` |

## Typography
- **Display / Headings:** `Newsreader` (serif fallback: `Georgia, 'Times New Roman', serif`)
- **UI & Body:** `IBM Plex Sans` (sans fallback: `system-ui, -apple-system, sans-serif`)
- **Clause References, Diffs & Telemetry:** `IBM Plex Mono` (mono fallback: `ui-monospace, SFMono-Regular, Menlo, monospace`) with `font-variant-numeric: tabular-nums`
- **Minimum readable size:** `12px` (never sub-12px micro-text)
- **Line measure:** `62ch–72ch` on prose explanations and quotes

## Structural Rules
- **No card-in-card nesting:** Use flat hairline-ruled sections and ledger rows (`border-top: 1px solid var(--rule)`) rather than rounded cards inside rounded cards.
- **No colored side-tab bars:** Verdict state is conveyed via explicit typographic badges and subtle full-perimeter tints, never thick `border-left` strips on rounded containers.
- **No chromatic glows or decorative gradients:** Flat elevation with hairline borders and neutral shadow on modals only.
- **Spacing scale:** Strict `4px / 8px` rhythm (`8, 12, 16, 20, 24, 32, 40px`).
- **Corner radii:** `6px` for controls/badges, `10px` for top-level panels and dialogs.
