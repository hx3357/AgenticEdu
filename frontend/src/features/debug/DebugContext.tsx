import { createContext, useCallback, useContext, useMemo, useState, type PropsWithChildren } from 'react'

// Module-level state — allows non-React code to read the current debug flag
// without subscribing to context.
let _isDebug = false

/** Returns the current debug flag. Safe to call anywhere (inside or outside React). */
export function getIsDebug(): boolean {
  return _isDebug
}

// ---------------------------------------------------------------------------
// React context — provides toggle capability to components
// ---------------------------------------------------------------------------

interface DebugContextValue {
  isDebug: boolean
  setIsDebug: (enabled: boolean) => void
}

const DebugContext = createContext<DebugContextValue>({
  isDebug: false,
  setIsDebug: () => {},
})

export function DebugProvider({ children }: PropsWithChildren) {
  const [isDebug, setIsDebugState] = useState(false)

  const setIsDebug = useCallback((enabled: boolean) => {
    _isDebug = enabled
    setIsDebugState(enabled)
  }, [])

  const value = useMemo(() => ({ isDebug, setIsDebug }), [isDebug, setIsDebug])

  return <DebugContext.Provider value={value}>{children}</DebugContext.Provider>
}

/** React hook — subscribe to debug state changes inside components. */
export function useDebug(): DebugContextValue {
  return useContext(DebugContext)
}
