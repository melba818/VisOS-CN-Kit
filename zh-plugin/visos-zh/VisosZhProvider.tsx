'use client'

import { useEffect, useState, useCallback, useRef } from 'react'
import { EXACT_DICT, REGEX_RULES } from './dict'

type Lang = 'zh' | 'en'

const STORAGE_KEY = 'visos-cn-kit-lang'
const TRANSLATABLE_ATTRS = ['placeholder', 'title', 'aria-label'] as const
const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'CODE', 'PRE', 'SVG', 'CANVAS'])
const FONT_STYLE_ID = 'visos-cn-kit-fonts'

const LOWER_DICT: Record<string, string> = (() => {
  const map: Record<string, string> = {}
  for (const [k, v] of Object.entries(EXACT_DICT)) {
    const lk = k.trim().toLowerCase()
    if (!(lk in map)) map[lk] = v
  }
  return map
})()

function translateText(raw: string): string {
  if (!raw) return raw
  const match = raw.match(/^(\s*)([\s\S]*?)(\s*)$/)
  if (!match) return raw
  const [, leading, core, trailing] = match
  if (!core || !/[A-Za-z]/.test(core)) return raw

  const normalized = core.replace(/\s+/g, ' ')

  // 1. Exact match
  const exact = EXACT_DICT[normalized]
  if (exact) return leading + exact + trailing

  // 2. Trailing colon / ellipsis match (e.g. "Confidence:" or "Loading...")
  const punct = normalized.match(/^(.+?)([:：…]+|\.\.\.)$/)
  if (punct) {
    const base = EXACT_DICT[punct[1].trim()]
    if (base) {
      const suffix = punct[2] === ':' ? '：' : punct[2]
      return leading + base + suffix + trailing
    }
  }

  // 3. Regex dynamic templates
  for (const rule of REGEX_RULES) {
    if (rule.pattern.test(normalized)) {
      const replaced = normalized.replace(rule.pattern, rule.replace as string)
      if (replaced !== normalized) return leading + replaced + trailing
    }
  }

  // 4. Case-insensitive fallback for longer phrases (>= 4 chars) to avoid clobbering codes
  if (normalized.length >= 4) {
    const ci = LOWER_DICT[normalized.toLowerCase()]
    if (ci) return leading + ci + trailing
  }

  return raw
}

function shouldSkipElement(el: Element | null): boolean {
  let cur: Element | null = el
  while (cur) {
    if (SKIP_TAGS.has(cur.tagName)) return true
    if (cur.hasAttribute('data-no-translate') || cur.getAttribute('contenteditable') === 'true') {
      return true
    }
    cur = cur.parentElement
  }
  return false
}

export function VisosZhProvider() {
  const [lang, setLang] = useState<Lang>('zh')
  const [mounted, setMounted] = useState(false)

  const originalTextMapRef = useRef<WeakMap<Text, string>>(new WeakMap())
  const originalAttrMapRef = useRef<WeakMap<Element, Record<string, string>>>(new WeakMap())
  const applyingRef = useRef(false)
  const rafRef = useRef<number | null>(null)
  const langRef = useRef<Lang>('zh')
  const originalTitleRef = useRef<string>('')

  const applyToTextNode = useCallback((node: Text, targetLang: Lang) => {
    const parent = node.parentElement
    if (!parent || shouldSkipElement(parent)) return

    const map = originalTextMapRef.current
    const current = node.nodeValue ?? ''
    if (!current.trim()) return

    if (targetLang === 'zh') {
      const prevOriginal = map.get(node)
      // If React changed the node text to a new English string, refresh cached original
      const expectedTranslated = prevOriginal !== undefined ? translateText(prevOriginal) : undefined
      if (prevOriginal === undefined || (current !== expectedTranslated && /[A-Za-z]/.test(current))) {
        map.set(node, current)
      }
      const source = map.get(node) ?? current
      const translated = translateText(source)
      if (translated !== current) {
        node.nodeValue = translated
      }
    } else {
      const orig = map.get(node)
      if (orig !== undefined && current !== orig) {
        node.nodeValue = orig
      }
    }
  }, [])

  const applyToElementAttrs = useCallback((el: Element, targetLang: Lang) => {
    if (shouldSkipElement(el)) return
    const attrMap = originalAttrMapRef.current

    for (const attr of TRANSLATABLE_ATTRS) {
      const val = el.getAttribute(attr)
      if (!val) continue

      let saved = attrMap.get(el)
      if (targetLang === 'zh') {
        const prevOrig = saved?.[attr]
        const expected = prevOrig !== undefined ? translateText(prevOrig) : undefined
        if (prevOrig === undefined || (val !== expected && /[A-Za-z]/.test(val))) {
          if (!saved) {
            saved = {}
            attrMap.set(el, saved)
          }
          saved[attr] = val
        }
        const source = saved?.[attr] ?? val
        const translated = translateText(source)
        if (translated !== val) {
          el.setAttribute(attr, translated)
        }
      } else if (saved?.[attr] !== undefined && val !== saved[attr]) {
        el.setAttribute(attr, saved[attr])
      }
    }
  }, [])

  const applyTree = useCallback(
    (root: Node, targetLang: Lang) => {
      if (applyingRef.current) return
      applyingRef.current = true
      try {
        if (root.nodeType === Node.TEXT_NODE) {
          applyToTextNode(root as Text, targetLang)
          return
        }
        if (root.nodeType === Node.ELEMENT_NODE) {
          applyToElementAttrs(root as Element, targetLang)
        }

        const walker = document.createTreeWalker(
          root,
          NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
          null
        )
        let cur: Node | null = walker.nextNode()
        while (cur) {
          if (cur.nodeType === Node.TEXT_NODE) {
            applyToTextNode(cur as Text, targetLang)
          } else if (cur.nodeType === Node.ELEMENT_NODE) {
            applyToElementAttrs(cur as Element, targetLang)
          }
          cur = walker.nextNode()
        }

        if (targetLang === 'zh') {
          if (!originalTitleRef.current && document.title) {
            originalTitleRef.current = document.title
          }
          const zhTitle = translateText(originalTitleRef.current || document.title)
          if (zhTitle && document.title !== zhTitle) document.title = zhTitle
          document.documentElement.lang = 'zh-CN'
        } else {
          if (originalTitleRef.current && document.title !== originalTitleRef.current) {
            document.title = originalTitleRef.current
          }
          document.documentElement.lang = 'en'
        }
      } finally {
        applyingRef.current = false
      }
    },
    [applyToElementAttrs, applyToTextNode]
  )

  const syncChineseFontStyle = useCallback((targetLang: Lang) => {
    let styleEl = document.getElementById(FONT_STYLE_ID)
    if (targetLang === 'zh') {
      if (!styleEl) {
        styleEl = document.createElement('style')
        styleEl.id = FONT_STYLE_ID
        styleEl.textContent = `
          :root {
            --font-sans: 'DM Sans', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', system-ui, -apple-system, sans-serif;
            --font-display: 'Syne', 'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', sans-serif;
          }
        `
        document.head.appendChild(styleEl)
      }
    } else if (styleEl) {
      styleEl.remove()
    }
  }, [])

  // Initial load from localStorage
  useEffect(() => {
    let initial: Lang = 'zh'
    try {
      const stored = localStorage.getItem(STORAGE_KEY)
      if (stored === 'en' || stored === 'zh') initial = stored
    } catch {
      // ignore storage restrictions
    }
    langRef.current = initial
    setLang(initial)
    setMounted(true)
  }, [])

  // Apply translation + observe live DOM updates
  useEffect(() => {
    if (!mounted) return
    langRef.current = lang
    syncChineseFontStyle(lang)
    applyTree(document.body, lang)

    const pendingNodes = new Set<Node>()
    const scheduleFlush = () => {
      if (rafRef.current !== null) return
      rafRef.current = window.requestAnimationFrame(() => {
        rafRef.current = null
        if (langRef.current !== 'zh') {
          pendingNodes.clear()
          return
        }
        const nodes = Array.from(pendingNodes)
        pendingNodes.clear()
        for (const n of nodes) {
          if (document.body.contains(n)) {
            applyTree(n, 'zh')
          }
        }
      })
    }

    const observer = new MutationObserver((mutations) => {
      if (applyingRef.current || langRef.current !== 'zh') return
      for (const m of mutations) {
        if (m.type === 'characterData') {
          pendingNodes.add(m.target)
        } else if (m.type === 'attributes') {
          pendingNodes.add(m.target)
        } else if (m.type === 'childList') {
          m.addedNodes.forEach((n) => pendingNodes.add(n))
        }
      }
      if (pendingNodes.size > 0) scheduleFlush()
    })

    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: [...TRANSLATABLE_ATTRS],
    })

    return () => {
      observer.disconnect()
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current)
        rafRef.current = null
      }
    }
  }, [lang, mounted, applyTree, syncChineseFontStyle])

  const toggleLang = useCallback(() => {
    setLang((prev) => {
      const next: Lang = prev === 'zh' ? 'en' : 'zh'
      try {
        localStorage.setItem(STORAGE_KEY, next)
      } catch {
        // ignore
      }
      return next
    })
  }, [])

  // Hotkey Alt+L to toggle Chinese / English instantly
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && !e.ctrlKey && !e.metaKey && e.key.toLowerCase() === 'l') {
        e.preventDefault()
        toggleLang()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [toggleLang])

  if (!mounted) return null

  return (
    <button
      type="button"
      data-no-translate="true"
      onClick={toggleLang}
      title={lang === 'zh' ? '切换界面语言为英文 (Alt+L)' : 'Switch UI language to Chinese (Alt+L)'}
      style={{
        position: 'fixed',
        right: '14px',
        bottom: '14px',
        zIndex: 9999,
        display: 'inline-flex',
        alignItems: 'center',
        gap: '6px',
        padding: '5px 10px',
        borderRadius: '999px',
        fontSize: '11px',
        fontWeight: 600,
        lineHeight: 1,
        border: '1px solid var(--border, rgba(255,255,255,0.14))',
        background: 'var(--card, rgba(16,16,16,0.88))',
        color: 'var(--foreground, #f0ede6)',
        backdropFilter: 'blur(8px)',
        boxShadow: '0 4px 14px rgba(0,0,0,0.28)',
        cursor: 'pointer',
        opacity: 0.85,
      }}
      onMouseEnter={(e) => { e.currentTarget.style.opacity = '1' }}
      onMouseLeave={(e) => { e.currentTarget.style.opacity = '0.85' }}
    >
      <span style={{ color: lang === 'zh' ? 'var(--primary, #00d4b4)' : 'var(--muted-foreground, #888)' }}>
        中
      </span>
      <span style={{ opacity: 0.35 }}>/</span>
      <span style={{ color: lang === 'en' ? 'var(--primary, #00d4b4)' : 'var(--muted-foreground, #888)' }}>
        EN
      </span>
    </button>
  )
}
