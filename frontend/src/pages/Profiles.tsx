/** Profiller: bir program öne gelince kendi sahnesi oynar, programdan çıkınca normal sahneye dönülür. */
import {
  AppWindowIcon,
  CaretDownIcon,
  CheckIcon,
  FilmSlateIcon,
  PencilSimpleIcon,
  PlusIcon,
  StackIcon,
  TrashIcon,
  WarningIcon,
} from '@phosphor-icons/react'
import { DropdownMenu } from 'radix-ui'
import { useState } from 'react'
import { bridge } from '../bridge/api'
import type { Preset, Profile } from '../bridge/types'
import { MiniBoard } from '../components/KeyboardView'
import { TopBar } from '../components/TopBar'
import { Button, IconButton, MenuItem, MenuSeparator, Toggle, menuContent, menuItem } from '../components/ui'
import { t, tx } from '../i18n'
import { actions, useApp } from '../store/app'
import { Group } from './Settings'

/** kurgu programları: kullanıcının günlük araçları */
const KNOWN: { exe: string; name: string; scene: string }[] = [
  { exe: 'adobe premiere pro.exe', name: 'Adobe Premiere Pro', scene: 'edit' },
  { exe: 'afterfx.exe', name: 'Adobe After Effects', scene: 'edit' },
  { exe: 'resolve.exe', name: 'DaVinci Resolve', scene: 'edit' },
  { exe: 'adobe media encoder.exe', name: 'Adobe Media Encoder', scene: 'breathing' },
]

function sceneName(p: Preset | undefined): string {
  if (!p) return t('Silinmiş sahne')
  return p.builtin ? tx(p.name) : p.name
}

function ScenePicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const presets = useApp((s) => s.presets)
  const geom = useApp((s) => s.geom)
  const current = presets.find((p) => p.id === value)
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          className={`flex h-[30px] w-[220px] items-center gap-2 rounded-md border bg-raised px-2 text-left text-sm outline-none hover:border-line-strong focus-visible:border-tally ${
            current ? 'border-line text-dim' : 'border-[#c98a6b]/60 text-muted'
          }`}
        >
          {current ? (
            <span className="w-[42px] shrink-0 overflow-hidden rounded-[3px]">
              <MiniBoard geom={geom} colors={current.thumb} />
            </span>
          ) : (
            <WarningIcon size={15} weight="light" className="shrink-0" />
          )}
          <span className="min-w-0 flex-1 truncate">{sceneName(current)}</span>
          <CaretDownIcon size={12} className="shrink-0 text-faint" />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className={`${menuContent} max-h-[360px] overflow-y-auto`} sideOffset={4} align="end">
          {presets.map((p) => (
            <DropdownMenu.Item key={p.id} className={`${menuItem} h-[34px]`} onSelect={() => onChange(p.id)}>
              <span className="w-[42px] shrink-0 overflow-hidden rounded-[3px]">
                <MiniBoard geom={geom} colors={p.thumb} />
              </span>
              <span className="flex-1 truncate">{sceneName(p)}</span>
              {p.id === value && <CheckIcon size={13} weight="bold" className="text-tally" />}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

function RuleRow({ rule, active, onChange, onRemove }: { rule: Profile; active: boolean; onChange: (r: Profile) => void; onRemove: () => void }) {
  const known = KNOWN.some((k) => k.exe === rule.exe)
  const Icon = known ? FilmSlateIcon : AppWindowIcon
  return (
    <div className={`flex items-center gap-3 px-4 py-2.5 ${active ? 'bg-tally/[0.05]' : ''}`}>
      <div className="grid size-8 shrink-0 place-items-center rounded-md border border-line bg-raised text-dim">
        <Icon size={17} weight="light" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-base text-text">{rule.name || rule.exe}</span>
          {active && (
            <span className="label flex items-center gap-1 text-tally">
              <CheckIcon size={11} weight="bold" />
              {t('Şu an açık')}
            </span>
          )}
        </div>
        <div className="num truncate text-xs text-faint">{rule.exe}</div>
      </div>
      <ScenePicker value={rule.scene} onChange={(scene) => onChange({ ...rule, scene })} />
      <IconButton icon={TrashIcon} label={t('Kuralı sil')} onClick={onRemove} />
    </div>
  )
}

function AddRule({ existing, onAdd }: { existing: string[]; onAdd: (r: Profile) => void }) {
  const [programs, setPrograms] = useState<string[] | null>(null)
  const [typing, setTyping] = useState(false)
  const [text, setText] = useState('')
  const presets = useApp((s) => s.presets)
  const fallback = presets.some((p) => p.id === 'edit') ? 'edit' : (presets[0]?.id ?? '')
  const pick = (exe: string, name = '', scene = fallback) => {
    const sid = presets.some((p) => p.id === scene) ? scene : fallback
    onAdd({ exe, name, scene: sid })
  }
  const commit = () => {
    const v = text.trim()
    if (v) pick(v)
    setText('')
    setTyping(false)
  }

  if (typing)
    return (
      <div className="flex items-center gap-2 px-4 py-2.5">
        <input
          autoFocus
          value={text}
          placeholder={t('Programın exe adı, ör. photoshop.exe')}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') commit()
            if (e.key === 'Escape') setTyping(false)
          }}
          className="num h-[30px] min-w-0 flex-1 rounded-md border border-line bg-raised px-2 text-sm text-text outline-none placeholder:text-faint focus:border-tally"
        />
        <Button primary onClick={commit}>
          {t('Ekle')}
        </Button>
        <Button onClick={() => setTyping(false)}>{t('Vazgeç')}</Button>
      </div>
    )

  return (
    <div className="px-4 py-2.5">
      <DropdownMenu.Root
        onOpenChange={(open) => {
          if (open) void bridge.call('system.programs').then(setPrograms, () => setPrograms([]))
        }}
      >
        <DropdownMenu.Trigger asChild>
          <Button icon={PlusIcon}>{t('Kural ekle')}</Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content className={menuContent} sideOffset={4} align="start">
            <div className="label px-2 pb-1 pt-1.5 text-faint">{t('Kurgu programları')}</div>
            {KNOWN.map((k) => (
              <MenuItem
                key={k.exe}
                icon={FilmSlateIcon}
                disabled={existing.includes(k.exe)}
                onSelect={() => pick(k.exe, k.name, k.scene)}
              >
                {k.name}
              </MenuItem>
            ))}
            <MenuSeparator />
            <DropdownMenu.Sub>
              <DropdownMenu.SubTrigger className={menuItem}>
                <AppWindowIcon size={15} weight="light" className="shrink-0 text-muted" />
                <span className="flex-1">{t('Açık programlardan')}</span>
                <CaretDownIcon size={11} className="-rotate-90 text-faint" />
              </DropdownMenu.SubTrigger>
              <DropdownMenu.Portal>
                <DropdownMenu.SubContent className={`${menuContent} max-h-[320px] overflow-y-auto`} sideOffset={6}>
                  {programs === null && <div className="px-2 py-1.5 text-sm text-muted">{t('Okunuyor…')}</div>}
                  {programs?.length === 0 && <div className="px-2 py-1.5 text-sm text-muted">{t('Açık program yok')}</div>}
                  {programs?.map((exe) => (
                    <DropdownMenu.Item
                      key={exe}
                      className={menuItem}
                      disabled={existing.includes(exe)}
                      onSelect={() => pick(exe, KNOWN.find((k) => k.exe === exe)?.name ?? '')}
                    >
                      <span className="num flex-1 truncate text-xs">{exe}</span>
                    </DropdownMenu.Item>
                  ))}
                </DropdownMenu.SubContent>
              </DropdownMenu.Portal>
            </DropdownMenu.Sub>
            <MenuItem icon={PencilSimpleIcon} onSelect={() => setTyping(true)}>
              {t('Elle yaz…')}
            </MenuItem>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  )
}

function Status() {
  const lighting = useApp((s) => s.lighting)
  const settings = useApp((s) => s.settings)
  const presets = useApp((s) => s.presets)
  let text: string
  if (!settings.profilesEnabled) text = t('Profiller kapalı: her zaman seçtiğin sahne oynar.')
  else if (!lighting.enabled) text = t('Yazılım ışığı kapalı: klavye kendi efektini oynatıyor, profiller beklemede.')
  else if (lighting.profile)
    text = t('Şu an {program} önde: klavyede “{scene}” sahnesi.', {
      program: lighting.profile.name,
      scene: sceneName(presets.find((p) => p.id === lighting.preset)),
    })
  else text = t('Öndeki programın kuralı yok: seçtiğin sahne oynuyor.')
  return <p className="px-4 py-3 text-sm text-dim">{text}</p>
}

export function Profiles() {
  const settings = useApp((s) => s.settings)
  const active = useApp((s) => s.lighting.profile?.exe ?? null)
  const rules = settings.profiles
  const save = (profiles: Profile[]) => void actions.setSettings({ profiles })

  return (
    <>
      <TopBar title={t('Profiller')} />
      <div className="min-h-0 flex-1 overflow-y-auto bg-stage">
        <div className="mx-auto w-full max-w-[760px] px-6 py-6">
          <div className="mb-5 flex items-start gap-4">
            <div className="min-w-0 flex-1">
              <h2 className="text-xl font-medium text-text">{t('Programa göre sahne')}</h2>
              <p className="mt-1 text-sm leading-[19px] text-muted">
                {t(
                  'Bir program öne gelince seçtiğin sahne oynar, programdan çıkınca normal sahneye dönülür. Program öndeyken elle sahne seçersen, başka bir programa geçene kadar senin seçimin kalır.',
                )}
              </p>
            </div>
            <div className="pt-1">
              <Toggle
                checked={settings.profilesEnabled}
                onChange={(profilesEnabled) => void actions.setSettings({ profilesEnabled })}
                label={settings.profilesEnabled ? t('Açık') : t('Kapalı')}
              />
            </div>
          </div>

          <Group title={t('Durum')} icon={StackIcon}>
            <Status />
          </Group>

          <Group title={t('Kurallar')} icon={AppWindowIcon}>
            {rules.length === 0 && (
              <p className="px-4 py-3 text-sm text-muted">
                {t('Henüz kural yok. Kurgu programlarından birini ya da açık bir programı ekle.')}
              </p>
            )}
            {rules.map((r, i) => (
              <RuleRow
                key={r.exe}
                rule={r}
                active={active === r.exe}
                onChange={(next) => save(rules.map((x, j) => (j === i ? next : x)))}
                onRemove={() => save(rules.filter((_, j) => j !== i))}
              />
            ))}
            <AddRule existing={rules.map((r) => r.exe)} onAdd={(r) => save([...rules, r])} />
          </Group>
        </div>
      </div>
    </>
  )
}
