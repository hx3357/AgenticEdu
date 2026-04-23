import { useEffect, type PropsWithChildren } from 'react'
import { MODAL_MAX_WIDTH } from '../features/courses/constants'

interface ModalProps extends PropsWithChildren {
  open: boolean
  title: string
  onClose: () => void
  maxWidth?: number
}

export function Modal({ open, title, onClose, maxWidth = MODAL_MAX_WIDTH, children }: ModalProps) {
  // ESC 关闭
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [open, onClose])

  if (!open) return null

  return (
    <div className="modal-backdrop">
      <div className="modal-card" style={{ maxWidth }}>
        <div className="modal-header">
          <span className="modal-title">{title}</span>
          <button className="modal-close" onClick={onClose} aria-label="关闭">
            ✕
          </button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}
