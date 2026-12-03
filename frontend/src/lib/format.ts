const nf = new Map<number, Intl.NumberFormat>()

/** Türkçe sayı: ondalık virgül. fmt(7, 1) -> "7,0" */
export function fmt(v: number, digits = 0): string {
  let f = nf.get(digits)
  if (!f) {
    f = new Intl.NumberFormat('tr-TR', { minimumFractionDigits: digits, maximumFractionDigits: digits })
    nf.set(digits, f)
  }
  return f.format(v)
}

/** Türkçede yüzde işareti önde: "%0,4" */
export const pct = (v: number, digits = 1) => '%' + fmt(v, digits)

export const hex2 = (n: number) => '0x' + n.toString(16).toUpperCase().padStart(2, '0')
