import { getLang } from '../i18n'

const nf = new Map<string, Intl.NumberFormat>()

/** Sayı, arayüz diline göre: Türkçede ondalık virgül. fmt(7, 1) -> "7,0" (İngilizcede "7.0") */
export function fmt(v: number, digits = 0): string {
  const lang = getLang()
  const key = `${lang}${digits}`
  let f = nf.get(key)
  if (!f) {
    f = new Intl.NumberFormat(lang === 'en' ? 'en-US' : 'tr-TR', { minimumFractionDigits: digits, maximumFractionDigits: digits })
    nf.set(key, f)
  }
  return f.format(v)
}

/** Türkçede yüzde işareti önde: "%0,4"; İngilizcede sonda: "0.4%" */
export const pct = (v: number, digits = 1) => (getLang() === 'en' ? fmt(v, digits) + '%' : '%' + fmt(v, digits))

export const hex2 = (n: number) => '0x' + n.toString(16).toUpperCase().padStart(2, '0')
