'use client'

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { englishLabels } from './labels'

type Language = 'zh' | 'en'
const STORAGE_KEY = 'visos-cn-kit-lang'
const LanguageContext = createContext<Language>('zh')

// Only render labels supplied by the UI. Never inspect or rewrite the DOM,
// dataset values, annotation classes, canvas content or form inputs.
const chinese = (zh: string, _en?: string) => zh
const english = (zh: string, en?: string) => en ?? englishLabels.get(zh) ?? zh
export function useUi() {
  return useContext(LanguageContext) === 'en' ? english : chinese
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [stored, setLanguage] = useState<Language | null>(null)
  const language = stored ?? 'zh'
  const toggle = useCallback(() => setLanguage(current => current === 'zh' ? 'en' : 'zh'), [])

  useEffect(() => {
    try {
      setLanguage(localStorage.getItem(STORAGE_KEY) === 'en' ? 'en' : 'zh')
    } catch { setLanguage('zh') }

    const onKeyDown = (event: KeyboardEvent) => {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return
      if (event.key.toLowerCase() !== 'l' && event.code !== 'KeyL') return
      event.preventDefault()
      if (!event.repeat) toggle()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [toggle])

  useEffect(() => {
    if (!stored) return
    document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en'
    try { localStorage.setItem(STORAGE_KEY, language) } catch { /* Keep this session usable. */ }
  }, [stored, language])

  const label = language === 'zh' ? '切换到英文 (Alt+L)' : 'Switch to Chinese (Alt+L)'
  return (
    <LanguageContext.Provider value={language}>
      {children}
      <button
        type="button"
        title={label}
        aria-label={label}
        aria-keyshortcuts="Alt+L"
        data-no-translate
        className="fixed bottom-3.5 right-3.5 z-40 inline-flex items-center gap-1.5 rounded-full border border-border bg-card/90 px-2.5 py-1 text-xs font-semibold text-muted-foreground shadow-md backdrop-blur-sm hover:bg-card"
        onClick={toggle}
      >
        <span className={language === 'zh' ? 'text-primary' : undefined}>中</span>
        <span className="opacity-40">/</span>
        <span className={language === 'en' ? 'text-primary' : undefined}>EN</span>
      </button>
    </LanguageContext.Provider>
  )
}