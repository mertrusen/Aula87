/** Ayarlar: ışık akışı (akıcılık), dil, önizlemedeki klavye harfleri, tepside çalışma, Windows ile başlatma, klavyenin
 *  hafızası, hakkında. */
import { CpuIcon, GaugeIcon, InfoIcon, KeyboardIcon, PowerIcon, TranslateIcon, type Icon } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Language, Legends } from '../bridge/types'
import { TopBar, linkName } from '../components/TopBar'
import { Readout, Segmented, Toggle } from '../components/ui'
import { t, tk } from '../i18n'
import { fmt, pct } from '../lib/format'
import { LEGEND_SETS, legendFor, type LegendSet } from '../lib/legends'
import { actions, useApp } from '../store/app'

export function Group({ title, icon: I, children }: { title: string; icon: Icon; children: ReactNode }) {
  return (
    <section className="mb-5 rounded-lg border border-line bg-base">
      <header className="flex h-10 items-center gap-2 border-b border-line px-4">
        <I size={15} weight="light" className="text-muted" />
        <h2 className="label">{title}</h2>
      </header>
      <div className="divide-y divide-line">{children}</div>
    </section>
  )
}

export function SettingRow({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-start gap-6 px-4 py-3.5">
      <div className="min-w-0 flex-1">
        <div className="text-base text-text">{label}</div>
        {hint && <div className="mt-1 text-xs leading-[16px] text-muted">{hint}</div>}
      </div>
      <div className="flex shrink-0 items-center pt-0.5">{children}</div>
    </div>
  )
}

const LEGEND_NAMES: Record<LegendSet, string> = {
  us: tk('ABD'),
  'tr-q': tk('ABD + Türkçe Q'),
  'tr-f': tk('Türkçe F'),
}

const LEGEND_HINTS: Record<LegendSet, string> = {
  us: tk('Standart ABD baskısı'),
  'tr-q': tk('ABD dizilimli, tuşlarında Türkçe harfler'),
  'tr-f': tk('Türkçe F dizilimi'),
}

/** her takımdan aynı altı tuş: farkın görüldüğü yer */
const SAMPLE = ['KeyQ', 'KeyI', 'BracketLeft', 'Semicolon', 'Quote', 'Comma']

function MiniCap({ set, id }: { set: LegendSet; id: string }) {
  const label = id.startsWith('Key') ? id.slice(3) : ''
  const l = legendFor(set, id, label)
  return (
    <span className="relative grid size-[26px] place-items-center rounded-[4px] border border-[#0B0B0A] bg-[#2A2A28] shadow-[inset_0_-2px_0_rgb(0_0_0/0.35)]">
      {l.corner && <span className="absolute left-[3px] top-[1px] text-[8px] leading-none text-faint">{l.corner}</span>}
      {l.shift && <span className="absolute left-0 right-0 top-[2px] text-center text-[8px] leading-none text-muted">{l.shift}</span>}
      <span className={`text-[12px] font-medium leading-none text-dim ${l.shift ? 'mt-[7px]' : ''}`}>{l.main}</span>
    </span>
  )
}

function LegendPicker() {
  const settings = useApp((s) => s.settings)
  const value = settings.legends
  const options: { v: Legends; set: LegendSet; name: string; hint: string }[] = [
    {
      v: 'auto',
      set: settings.system.legends,
      name: t('Otomatik'),
      hint: t('Windows klavye düzenine göre: {name}', { name: t(LEGEND_NAMES[settings.system.legends]) }),
    },
    ...LEGEND_SETS.map((set) => ({ v: set as Legends, set, name: t(LEGEND_NAMES[set]), hint: t(LEGEND_HINTS[set]) })),
  ]
  return (
    <div role="radiogroup" className="grid grid-cols-1 gap-2 px-4 pb-4">
      {options.map((o) => {
        const on = o.v === value
        return (
          <button
            key={o.v}
            role="radio"
            aria-checked={on}
            onClick={() => void actions.setSettings({ legends: o.v })}
            className={`flex items-center gap-3 rounded-md border px-3 py-2.5 text-left transition-colors duration-100 ${
              on ? 'border-tally/70 bg-tally/[0.06]' : 'border-line hover:border-line-strong'
            }`}
          >
            <span className="flex gap-[3px]">
              {SAMPLE.map((id) => (
                <MiniCap key={id} set={o.set} id={id} />
              ))}
            </span>
            <span className="min-w-0 flex-1">
              <span className={`block truncate text-sm ${on ? 'text-text' : 'text-dim'}`}>{o.name}</span>
              <span className="block truncate text-xs text-muted">{o.hint}</span>
            </span>
            {/* seçim yalnızca renkle anlatılmasın: işaret de var */}
            <span className={`size-[14px] shrink-0 rounded-full border ${on ? 'border-[4px] border-tally' : 'border-line-strong'}`} />
          </button>
        )
      })}
    </div>
  )
}

/** Akıcılık kademeleri (aula87/lighting/engine.py SMOOTHNESS ile aynı sıra). Kare süresi = paket sayısı x paket
 *  aralığı: kademe yükseldikçe paketler sıklaşır, üst iki kademede kare başına paket de azalır (daha az renk). */
const SMOOTHNESS: { name: string; hint: string }[] = [
  { name: tk('Renkli'), hint: tk('Karede en çok renk (~9), ~9 kare/sn. Yavaş, renk geçişli sahneler için.') },
  { name: tk('Dengeli'), hint: tk('Varsayılan: ~11 kare/sn, karede ~7 renk. Kablosuzda en sağlam ayar.') },
  { name: tk('Akıcı'), hint: tk('~12,5 kare/sn, renk aynı: paketler daha sık gider. Hat gürültülüyse paket kaybı artar.') },
  {
    name: tk('Daha akıcı'),
    hint: tk('~14 kare/sn, renk aynı. Klavyenin güvenle kaldırdığı en sık paket; hat zayıfsa Aula87 paketleri kendisi seyreltir.'),
  },
  {
    name: tk('En akıcı'),
    hint: tk('~15,5 kare/sn ama karede yarı yarıya renk (~3): renk geçişleri basamaklı görünür. Ateş gibi hızlı efektler için.'),
  },
]

/** Seçili kademenin klavyedeki sonucu: arka ucun her saniye gönderdiği akış ve hat ölçümleri. */
function StreamNow() {
  const stream = useApp((s) => s.stream)
  const link = useApp((s) => s.link)
  const device = useApp((s) => s.device)
  const enabled = useApp((s) => s.lighting.enabled)
  let why = ''
  if (!device.connected) why = t('Klavye bağlı değil: ölçüm yok.')
  else if (device.awake === false) why = t('Klavye uykuda: bir tuşa basınca ölçüm gelir.')
  else if (!enabled) why = t('Işık klavyenin kendi efektinde: akış yok.')
  if (why) return <p className="px-4 pb-4 text-xs text-muted">{why}</p>
  return (
    <div className="mx-4 mb-4 grid grid-cols-4 gap-3 rounded-md border border-line px-3 py-2.5">
      <Readout value={fmt(stream.fps, 1)} caption={t('Kare/sn')} />
      <Readout value={String(stream.colors)} caption={t('Renk')} />
      <Readout value={fmt(link.spacingMs, 1)} unit="ms" caption={t('Paket aralığı')} />
      <Readout value={pct(link.lossPct)} caption={t('Kayıp')} />
    </div>
  )
}

function SmoothnessPicker() {
  const level = useApp((s) => s.settings.smoothness)
  const wired = useApp((s) => s.device.link === 'wired')
  const cur = SMOOTHNESS[level] ?? SMOOTHNESS[1]
  return (
    <div>
      <SettingRow
        label={t('Akıcılık')}
        hint={
          wired
            ? t('Kabloda etkisi yok: bütün klavye tek raporda gider, renk sınırı yok.')
            : t('Kablosuzda klavye saniyede sınırlı paket alır: kare hızı arttıkça karede daha az renk sığar. Değişiklik hemen klavyede görünür.')
        }
      >
        <GaugeIcon size={18} weight="light" className="text-faint" />
      </SettingRow>
      <div className="px-4 pb-3">
        <Segmented<string>
          className="w-full"
          value={String(level)}
          options={SMOOTHNESS.map((o, i) => ({ value: String(i), label: t(o.name) }))}
          onChange={(v) => void actions.setSettings({ smoothness: Number(v) })}
        />
        <p className="mt-1.5 text-xs leading-[16px] text-muted">{t(cur.hint)}</p>
      </div>
      {!wired && <StreamNow />}
    </div>
  )
}

export function Settings() {
  const s = useApp((st) => st.settings)
  const device = useApp((st) => st.device)
  const version = useApp((st) => st.version)
  const sysLang = s.system.language === 'tr' ? 'Türkçe' : 'English'

  return (
    <>
      <TopBar title={t('Ayarlar')} />
      <div className="min-h-0 flex-1 overflow-y-auto bg-stage">
        <div className="mx-auto w-full max-w-[760px] px-6 py-6">
          <Group title={t('Işık akışı')} icon={GaugeIcon}>
            <SmoothnessPicker />
          </Group>

          <Group title={t('Dil ve görünüm')} icon={TranslateIcon}>
            <SettingRow label={t('Dil')} hint={t('Otomatik: Windows diline uyar ({lang}).', { lang: sysLang })}>
              <Segmented<Language>
                className="w-[300px]"
                value={s.language}
                options={[
                  { value: 'auto', label: t('Otomatik') },
                  { value: 'tr', label: 'Türkçe' },
                  { value: 'en', label: 'English' },
                ]}
                onChange={(language) => void actions.setSettings({ language })}
              />
            </SettingRow>
            <div>
              <SettingRow
                label={t('Klavye harfleri')}
                hint={t('Önizlemedeki tuşların üstünde yazanlar. Klavyenin tuş düzenini değiştirmez, yalnızca ekrandaki çizimi.')}
              >
                <KeyboardIcon size={18} weight="light" className="text-faint" />
              </SettingRow>
              <LegendPicker />
            </div>
          </Group>

          <Group title={t('Çalışma')} icon={PowerIcon}>
            <SettingRow
              label={t('Kapatınca tepside çalışmaya devam et')}
              hint={t('Pencereyi kapatınca ışık sürer; Aula87 saatin yanındaki simgeden açılır.')}
            >
              <Toggle checked={s.closeToTray} onChange={(closeToTray) => void actions.setSettings({ closeToTray })} />
            </SettingRow>
            <SettingRow
              label={t('Windows ile başlat')}
              hint={
                s.autostartAvailable
                  ? t('Oturum açınca tepside gizli başlar.')
                  : t('Yalnızca kurulu sürümde (Aula87.exe) açılabilir; geliştirme sürümünde kapalı.')
              }
            >
              <span className={s.autostartAvailable ? '' : 'pointer-events-none opacity-40'}>
                <Toggle
                  checked={s.startWithWindows}
                  onChange={(startWithWindows) => void actions.setSettings({ startWithWindows })}
                />
              </span>
            </SettingRow>
          </Group>

          <Group title={t('Klavyenin hafızası')} icon={CpuIcon}>
            <SettingRow
              label={t('Uygulama kapalıyken')}
              hint={t(
                'Klavye kendi efektini oynatır: Aydınlatma > Klavye sekmesinde seçtiğin efekt, rengi, parlaklığı ve hızı klavyenin hafızasında kalır.',
              )}
            >
              <button
                className="inline-flex h-[26px] items-center rounded-md border border-line-strong px-2.5 text-sm text-dim hover:bg-hover hover:text-text"
                onClick={() => {
                  actions.setPage('lighting')
                  actions.setLeftTab('keyboard')
                }}
              >
                {t('Klavyenin efekti')}
              </button>
            </SettingRow>
            <SettingRow
              label={t('Tuş atamaları ve makrolar')}
              hint={t(
                'Resmi uygulamayla klavyeye yazdığın atamalar ve makrolar klavyenin hafızasında durur. Tuş Atama’da “Klavyeye yaz” açılırsa Aula87’nin atamaları ve makroları onların yerine geçer ve Aula87 kapalıyken de çalışır. Num Lock katmanı (Win + End) yalnızca Aula87 açıkken çalışır.',
              )}
            >
              <button
                className="inline-flex h-[26px] items-center rounded-md border border-line-strong px-2.5 text-sm text-dim hover:bg-hover hover:text-text"
                onClick={() => actions.setPage('keymap')}
              >
                {t('Tuş Atama')}
              </button>
            </SettingRow>
          </Group>

          <Group title={t('Hakkında')} icon={InfoIcon}>
            <div className="grid grid-cols-[160px_1fr] gap-y-2 px-4 py-3.5 text-sm">
              <span className="text-muted">{t('Sürüm')}</span>
              <span className="num text-dim">Aula87 {version}</span>
              <span className="text-muted">{t('Klavye')}</span>
              <span className="text-dim">
                {device.connected ? `${device.model ?? 'AULA F87'} · ${t(linkName(device))}` : t('Bağlı değil')}
              </span>
              <span className="text-muted">{t('Proje')}</span>
              <span className="num select-text text-dim">github.com/mertrusen/Aula87</span>
            </div>
          </Group>
        </div>
      </div>
    </>
  )
}
