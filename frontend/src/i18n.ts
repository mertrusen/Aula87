/** Dil. Kaynak metinler Türkçe; İngilizcesi ortak sözlükte (backend/aula87/resources/i18n/en.json, anahtar Türkçe
 *  metnin kendisi; tepsi menüsü de aynı sözlüğü kullanır).
 *
 *    t('Sahneler')               -> "Scenes"
 *    t('{n} katman', { n: 3 })   -> "3 layers"
 *
 *  Dil değişince App kökü yeniden kurulur (key), bütün bileşenler yeni dille çizilir. Arka uçtan gelen hazır metinler
 *  (efekt adları, parametreler, hazır sahne adları) da bu sözlükle çevrilir: tx(). */
import en from '@res/i18n/en.json'
import type { SettingsState } from './bridge/types'

export type Lang = 'tr' | 'en'

const EN = en as Record<string, string>
let lang: Lang = 'tr'

export function setLang(l: Lang): void {
  lang = l
  document.documentElement.lang = l
}

export function getLang(): Lang {
  return lang
}

export function resolveLang(s: SettingsState | undefined): Lang {
  if (!s) return 'tr'
  return s.language === 'auto' ? s.system.language : s.language
}

/** Arayüz metni */
export function t(s: string, vars?: Record<string, string | number>): string {
  let out = lang === 'en' ? (EN[s] ?? s) : s
  if (vars) out = out.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m))
  return out
}

/** Sabit tablodaki metni işaretler, olduğu gibi döndürür (çeviri gösterilirken t() ile yapılır). Sözlük denetimi
 *  (tools/i18n_check.py) t('…') ile birlikte bunları da toplar. */
export const tk = (s: string): string => s

let templates: { re: RegExp; out: string; names: string[] }[] | null = null

/** Değişken parçalı arka uç metni ("bir sahnede en fazla 16 katman"): sözlükteki kalıplardan ("… en fazla {MAX_LAYERS}
 *  katman") biriyle eşleşirse kalıbın çevirisine değerler yerleştirilir. */
function fromTemplate(s: string): string | null {
  if (!templates) {
    const esc = (p: string) => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    templates = Object.entries(EN)
      .filter(([k]) => /\{\w+\}/.test(k))
      .map(([k, out]) => {
        const names: string[] = []
        const body = k
          .split(/\{(\w+)\}/)
          .map((part, i) => (i % 2 ? (names.push(part), '(.+?)') : esc(part)))
          .join('')
        return { re: new RegExp(`^${body}$`), out, names }
      })
  }
  for (const { re, out, names } of templates) {
    const m = re.exec(s)
    if (m) return out.replace(/\{(\w+)\}/g, (all, n: string) => (names.includes(n) ? m[names.indexOf(n) + 1] : all))
  }
  return null
}

/** Arka uçtan gelen metin (efekt adı, açıklama, hazır sahne adı, hata): sözlükte varsa çevrilir, yoksa olduğu gibi */
export function tx(s: string | null | undefined): string {
  if (!s) return ''
  if (lang !== 'en' || s in EN) return t(s)
  return fromTemplate(s) ?? s
}

/** Katmanın tuş özeti; arka uç Türkçe kurar: "12 tuş", "3 grup", "Harfler, Rakamlar", "Tümü" */
export function txKeys(s: string): string {
  const m = /^(\d+) (tuş|grup)$/.exec(s)
  if (m) return t(m[2] === 'tuş' ? '{n} tuş' : '{n} grup', { n: m[1] })
  return s
    .split(', ')
    .map((p) => t(p))
    .join(', ')
}
