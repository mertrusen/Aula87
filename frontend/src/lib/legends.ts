/** Önizlemedeki tuş baskıları. Klavye haritası ANSI (87 tuş); aynı fiziksel tuşlara üç baskı takımı:
 *  - us:   ABD
 *  - tr-q: ABD dizilimli klavyede Türkçe Q harfleri (Türkiye'de satılan ANSI klavyeler; köşede ABD işareti)
 *  - tr-f: Türkçe F
 *  Tuş kimlikleri tarama koduna göre (KeyboardEvent.code), yani Windows'un o düzende yazdığı karakter. */
import type { Legends, SettingsState } from '../bridge/types'

export type LegendSet = Exclude<Legends, 'auto'>

/** main: büyük baskı; shift: üstte küçük (Shift ile); corner: sol üst köşede küçük (ABD işareti) */
export type Legend = { main: string; shift?: string; corner?: string }

const DIGITS = ['Digit1', 'Digit2', 'Digit3', 'Digit4', 'Digit5', 'Digit6', 'Digit7', 'Digit8', 'Digit9', 'Digit0']

function digits(shift: string[]): Record<string, Legend> {
  return Object.fromEntries(DIGITS.map((id, i) => [id, { main: String((i + 1) % 10), shift: shift[i] }]))
}

function row(ids: string[], letters: string): Record<string, Legend> {
  return Object.fromEntries(ids.map((id, i) => [id, { main: letters[i] }]))
}

const TOP = ['KeyQ', 'KeyW', 'KeyE', 'KeyR', 'KeyT', 'KeyY', 'KeyU', 'KeyI', 'KeyO', 'KeyP', 'BracketLeft', 'BracketRight']
const HOME = ['KeyA', 'KeyS', 'KeyD', 'KeyF', 'KeyG', 'KeyH', 'KeyJ', 'KeyK', 'KeyL', 'Semicolon', 'Quote']
const BOTTOM = ['KeyZ', 'KeyX', 'KeyC', 'KeyV', 'KeyB', 'KeyN', 'KeyM', 'Comma', 'Period', 'Slash']

const US: Record<string, Legend> = {
  Backquote: { main: '`', shift: '~' },
  ...digits(['!', '@', '#', '$', '%', '^', '&', '*', '(', ')']),
  Minus: { main: '-', shift: '_' },
  Equal: { main: '=', shift: '+' },
  BracketLeft: { main: '[', shift: '{' },
  BracketRight: { main: ']', shift: '}' },
  Backslash: { main: '\\', shift: '|' },
  Semicolon: { main: ';', shift: ':' },
  Quote: { main: "'", shift: '"' },
  Comma: { main: ',', shift: '<' },
  Period: { main: '.', shift: '>' },
  Slash: { main: '/', shift: '?' },
}

const TR_Q: Record<string, Legend> = {
  Backquote: { main: '"', shift: 'é' },
  ...digits(['!', "'", '^', '+', '%', '&', '/', '(', ')', '=']),
  Minus: { main: '*', shift: '?' },
  Equal: { main: '-', shift: '_' },
  KeyI: { main: 'I' },
  BracketLeft: { main: 'Ğ', corner: '[' },
  BracketRight: { main: 'Ü', corner: ']' },
  Backslash: { main: ',', shift: ';' },
  Semicolon: { main: 'Ş', corner: ';' },
  Quote: { main: 'İ', corner: "'" },
  Comma: { main: 'Ö', corner: ',' },
  Period: { main: 'Ç', corner: '.' },
  Slash: { main: '.', shift: ':' },
}

const TR_F: Record<string, Legend> = {
  Backquote: { main: '+', shift: '*' },
  ...digits(['!', '"', '^', '$', '%', '&', "'", '(', ')', '=']),
  Minus: { main: '/', shift: '?' },
  Equal: { main: '-', shift: '_' },
  ...row(TOP, 'FGĞIODRNHPQW'),
  Backslash: { main: 'X' },
  ...row(HOME, 'UİEAÜTKMLYŞ'),
  ...row(BOTTOM.slice(0, 8), 'JÖVCÇZSB'),
  Period: { main: '.', shift: ':' },
  Slash: { main: ',', shift: ';' },
}

const SETS: Record<LegendSet, Record<string, Legend>> = { us: US, 'tr-q': TR_Q, 'tr-f': TR_F }

/** Tuşun baskısı; takımda yoksa klavye haritasındaki ad (harfler, F tuşları, Esc…) */
export function legendFor(set: LegendSet, id: string, label: string): Legend {
  return SETS[set][id] ?? { main: label }
}

export function resolveLegends(s: SettingsState | undefined): LegendSet {
  if (!s) return 'us'
  return s.legends === 'auto' ? s.system.legends : s.legends
}

export const LEGEND_SETS: LegendSet[] = ['us', 'tr-q', 'tr-f']
