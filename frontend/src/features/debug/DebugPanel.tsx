import { useRef, useState } from 'react'
import { useDebug } from './DebugContext'

// Change to `false` to hide the debug panel in all environments.
const SHOW_DEBUG_PANEL = true

export function DebugPanel() {
  const { isDebug, setIsDebug } = useDebug()

  // Position state: null means "use CSS default (bottom-left)"
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null)
  const dragOrigin = useRef<{ mx: number; my: number; px: number; py: number } | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  if (!SHOW_DEBUG_PANEL) return null

  function onPointerDown(e: React.PointerEvent<HTMLSpanElement>) {
    // Only drag via the title bar
    e.preventDefault()
    const panel = panelRef.current
    if (!panel) return

    const rect = panel.getBoundingClientRect()
    dragOrigin.current = { mx: e.clientX, my: e.clientY, px: rect.left, py: rect.top }

    const onMove = (me: PointerEvent) => {
      if (!dragOrigin.current) return
      const dx = me.clientX - dragOrigin.current.mx
      const dy = me.clientY - dragOrigin.current.my
      setPos({ x: dragOrigin.current.px + dx, y: dragOrigin.current.py + dy })
    }

    const onUp = () => {
      dragOrigin.current = null
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }

    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }

  const posStyle: React.CSSProperties =
    pos !== null
      ? { left: pos.x, top: pos.y, bottom: 'auto', right: 'auto' }
      : {}

  return (
    <div ref={panelRef} className="debug-panel" style={posStyle}>
      <span className="debug-panel-title" onPointerDown={onPointerDown}>
        ⠿ DEBUG
      </span>
      <label className="debug-panel-row">
        <input
          type="checkbox"
          checked={isDebug}
          onChange={(e) => setIsDebug(e.target.checked)}
        />
        启用 Debug 模式
      </label>
    </div>
  )
}
