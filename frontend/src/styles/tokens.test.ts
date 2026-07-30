import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

/**
 * DESIGN.md color hex/rgba allowlist — tokens.css must not invent outside this set.
 * (Alpha variants of listed rgba values are not used; exact strings from DESIGN.md.)
 */
const DESIGN_COLOR_VALUES = new Set([
  '#494fdf',
  '#4f55f1',
  '#3a40c4',
  '#ffffff',
  '#191c1f',
  '#1f2226',
  '#3a3d40',
  '#505a63',
  '#5c5e60',
  '#8d969e',
  '#c9c9cd',
  'rgba(255,255,255,0.72)',
  '#000000',
  '#f4f4f4',
  '#0a0a0a',
  '#16181a',
  '#e2e2e7',
  'rgba(255,255,255,0.12)',
  'rgba(255,255,255,0.06)',
  '#00a87e',
  '#376cd5',
  '#007bc2',
  '#428619',
  '#006400',
  '#b09000',
  '#ec7e00',
  '#e61e49',
  '#e23b4a',
  '#8b0000',
  '#936d62',
])

const REQUIRED_DECLS = [
  '--color-primary:',
  '--color-canvas-light:',
  '--color-canvas-dark:',
  '--color-ink:',
  '--color-mute:',
  '--rounded-sm:',
  '--rounded-md:',
  '--rounded-lg:',
  '--rounded-full:',
  '--spacing-sm:',
  '--spacing-md:',
  '--spacing-lg:',
  '--spacing-xl:',
  '--component-button-primary-bg:',
  '--component-nav-bar-bg:',
  '--component-text-input-bg:',
  '--component-app-shell-bg:',
]

function normalizeColorLiteral(raw: string): string {
  return raw.replace(/\s+/g, '').toLowerCase()
}

describe('DESIGN.md → tokens.css', () => {
  const tokensPath = join(dirname(fileURLToPath(import.meta.url)), 'tokens.css')
  const css = readFileSync(tokensPath, 'utf8')

  it('declares required color, rounded, spacing, and component tokens', () => {
    for (const decl of REQUIRED_DECLS) {
      expect(css, `missing ${decl}`).toContain(decl)
    }
  })

  it('uses only DESIGN.md color literals (no invented palette)', () => {
    const colorAssign = /--color-[a-z0-9-]+:\s*([^;]+);/gi
    const allow = new Set(
      [...DESIGN_COLOR_VALUES].map((v) => normalizeColorLiteral(v)),
    )
    const invented: string[] = []
    for (const match of css.matchAll(colorAssign)) {
      const value = normalizeColorLiteral(match[1].trim())
      if (value.startsWith('var(')) continue
      if (!allow.has(value)) invented.push(`${match[0].trim()}`)
    }
    expect(invented).toEqual([])
  })
})
