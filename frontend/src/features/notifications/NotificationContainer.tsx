import { useEffect, useRef, type CSSProperties } from 'react'
import { getIsDebug } from '../debug/DebugContext'
import { useNotification } from './NotificationContext'
import type { NotificationConfig, NotificationItem, NotificationType } from './types'

// ---------------------------------------------------------------------------
// 图标（内联 SVG，无需额外依赖）
// ---------------------------------------------------------------------------

function InfoIcon() {
  return (
    <svg className="notif-icon notif-icon--info" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <circle cx="10" cy="10" r="9" strokeWidth="1.5" stroke="currentColor" />
      <path d="M10 9v5" strokeWidth="2" strokeLinecap="round" stroke="currentColor" />
      <circle cx="10" cy="6.5" r="1" fill="currentColor" />
    </svg>
  )
}

function WarningIcon() {
  return (
    <svg className="notif-icon notif-icon--warning" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <path
        d="M9.134 3.527c.39-.703 1.342-.703 1.732 0l6.928 12.5c.39.702-.098 1.473-.866 1.473H3.072c-.768 0-1.256-.771-.866-1.473l6.928-12.5Z"
        strokeWidth="1.5"
        stroke="currentColor"
      />
      <path d="M10 8v4" strokeWidth="2" strokeLinecap="round" stroke="currentColor" />
      <circle cx="10" cy="14.5" r="1" fill="currentColor" />
    </svg>
  )
}

function ErrorIcon() {
  return (
    <svg className="notif-icon notif-icon--error" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <circle cx="10" cy="10" r="9" strokeWidth="1.5" stroke="currentColor" />
      <path
        d="M7 7l6 6M13 7l-6 6"
        strokeWidth="2"
        strokeLinecap="round"
        stroke="currentColor"
      />
    </svg>
  )
}

const TYPE_ICONS: Record<NotificationType, () => JSX.Element> = {
  info: InfoIcon,
  warning: WarningIcon,
  error: ErrorIcon,
}

// ---------------------------------------------------------------------------
// 容器定位样式计算
// ---------------------------------------------------------------------------

function getContainerStyle(config: NotificationConfig): CSSProperties {
  const { horizontal, vertical } = config.position
  const style: CSSProperties = {
    position: 'fixed',
    zIndex: 9999,
    display: 'flex',
    flexDirection: 'column',
    gap: '8px',
    pointerEvents: 'none',
    // 过渡动画时长注入 CSS 变量，供子元素使用
    ['--notif-anim-duration' as string]: `${config.animationDuration}ms`,
  }

  // 垂直方向
  if (vertical === 'top') {
    style.top = '16px'
    style.flexDirection = 'column'
  } else {
    style.bottom = '16px'
    style.flexDirection = 'column-reverse'
  }

  // 水平方向
  if (horizontal === 'left') {
    style.left = '16px'
  } else if (horizontal === 'right') {
    style.right = '16px'
  } else {
    style.left = '50%'
    style.transform = 'translateX(-50%)'
  }

  return style
}

// ---------------------------------------------------------------------------
// 单条消息组件
// ---------------------------------------------------------------------------

interface NotificationItemProps {
  item: NotificationItem
  /** 在可见列表中的位置索引（0 = 最新/主要消息） */
  index: number
  onClose: (id: string) => void
  duration: number
}

function NotifItem({ item, index, onClose, duration }: NotificationItemProps) {
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // 自动消失
  useEffect(() => {
    if (duration <= 0) return
    timerRef.current = setTimeout(() => onClose(item.id), duration)
    return () => {
      if (timerRef.current !== null) clearTimeout(timerRef.current)
    }
  }, [item.id, duration, onClose])

  const opacity = Math.max(0.3, 1 - index * 0.15)
  const Icon = TYPE_ICONS[item.type]

  return (
    <div
      className={`notif-item notif-item--${item.type}`}
      style={{ opacity, pointerEvents: 'all' }}
      role="alert"
      aria-live="polite"
    >
      <div className="notif-header">
        <Icon />
        <span className="notif-title">{item.title}</span>
        <button
          className="notif-close"
          onClick={() => onClose(item.id)}
          aria-label="关闭通知"
        >
          ×
        </button>
      </div>
      {getIsDebug() && item.caller && (
        <div className="notif-caller">{item.caller}</div>
      )}
      <div className="notif-content">{item.content}</div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 容器组件
// ---------------------------------------------------------------------------

export function NotificationContainer() {
  const { items, config, remove } = useNotification()
  const { maxVisible, position } = config

  // 取前 maxVisible 条作为可见集合
  // vertical=bottom：items 末尾为最新，反转后 visible[0] 最新（显示在最下方）
  // vertical=top：items 开头为最新，visible[0] 最新（显示在最上方）
  const visible: NotificationItem[] =
    position.vertical === 'bottom'
      ? items.slice(-maxVisible).reverse()
      : items.slice(0, maxVisible)

  if (visible.length === 0) return null

  return (
    <div className="notif-container" style={getContainerStyle(config)}>
      {visible.map((item, index) => (
        <NotifItem
          key={item.id}
          item={item}
          index={index}
          onClose={remove}
          duration={config.duration}
        />
      ))}
    </div>
  )
}
