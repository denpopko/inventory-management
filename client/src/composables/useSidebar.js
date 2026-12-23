import { ref, computed, onMounted, onUnmounted } from 'vue'

const STORAGE_KEY = 'sidebar-collapsed'
// Below this width the sidebar is forced to icons-only (overlay when opened).
const NARROW_QUERY = '(max-width: 899px)'

const hasMatchMedia = typeof window !== 'undefined' && typeof window.matchMedia === 'function'

const readStored = () => {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    return v === null ? null : v === 'true'
  } catch {
    return null
  }
}

// Module-level so every consumer shares one state.
// manualCollapsed: the user's wide-screen choice (null = never chosen -> expanded).
const manualCollapsed = ref(readStored())
const isNarrow = ref(hasMatchMedia ? window.matchMedia(NARROW_QUERY).matches : false)
// Temporary "peek" on narrow screens. Never persisted.
const narrowExpanded = ref(false)

export function useSidebar() {
  // Why two separate pieces of state: auto-collapse is derived from viewport width and must
  // not overwrite the user's saved wide-screen preference, otherwise resizing a window once
  // would permanently lose their choice. On narrow screens the toggle only flips a
  // session-only "peek" flag; on wide screens it writes the persisted preference.
  const collapsed = computed(() =>
    isNarrow.value ? !narrowExpanded.value : manualCollapsed.value === true
  )
  // On narrow screens an expanded sidebar overlays content instead of squeezing it.
  const isOverlay = computed(() => isNarrow.value && narrowExpanded.value)

  const toggle = () => {
    if (isNarrow.value) {
      narrowExpanded.value = !narrowExpanded.value
      return
    }
    manualCollapsed.value = !collapsed.value
    try {
      localStorage.setItem(STORAGE_KEY, String(manualCollapsed.value))
    } catch {
      // storage unavailable (private mode); keep in-memory state only
    }
  }

  const closeOverlay = () => {
    narrowExpanded.value = false
  }

  let mql = null
  const onChange = (e) => {
    isNarrow.value = e.matches
    // Crossing a breakpoint resets the peek so we always land on the default for that size.
    narrowExpanded.value = false
  }

  onMounted(() => {
    if (!hasMatchMedia) return
    mql = window.matchMedia(NARROW_QUERY)
    isNarrow.value = mql.matches
    mql.addEventListener('change', onChange)
  })

  onUnmounted(() => {
    if (mql) mql.removeEventListener('change', onChange)
    mql = null
  })

  return { collapsed, isNarrow, isOverlay, toggle, closeOverlay }
}
