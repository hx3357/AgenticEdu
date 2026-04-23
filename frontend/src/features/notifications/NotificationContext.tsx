import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PropsWithChildren,
} from 'react'
import {
  DEFAULT_NOTIFICATION_CONFIG,
  type DisplayNotificationParams,
  type NotificationConfig,
  type NotificationItem,
} from './types'

// ---------------------------------------------------------------------------
// 模块级引用，允许非 React 代码直接调用
// ---------------------------------------------------------------------------

let _displayNotification: ((params: DisplayNotificationParams) => void) | null = null
let _setConfig: ((patch: Partial<NotificationConfig>) => void) | null = null

/** 全局展示通知。Provider 未挂载时降级为 console.warn。 */
export function displayNotification(params: DisplayNotificationParams): void {
  if (_displayNotification) {
    _displayNotification(params)
  } else {
    console.warn('[Notification] NotificationProvider not mounted', params)
  }
}

/** 运行时修改全局通知配置（部分更新）。 */
export function updateNotificationConfig(patch: Partial<NotificationConfig>): void {
  if (_setConfig) {
    _setConfig(patch)
  } else {
    console.warn('[Notification] NotificationProvider not mounted')
  }
}

// ---------------------------------------------------------------------------
// React Context
// ---------------------------------------------------------------------------

interface NotificationContextValue {
  items: NotificationItem[]
  config: NotificationConfig
  remove: (id: string) => void
  setConfig: (patch: Partial<NotificationConfig>) => void
}

const NotificationContext = createContext<NotificationContextValue>({
  items: [],
  config: DEFAULT_NOTIFICATION_CONFIG,
  remove: () => {},
  setConfig: () => {},
})

// ---------------------------------------------------------------------------
// Provider
// ---------------------------------------------------------------------------

export function NotificationProvider({ children }: PropsWithChildren) {
  const [items, setItems] = useState<NotificationItem[]>([])
  const [config, setConfigState] = useState<NotificationConfig>(DEFAULT_NOTIFICATION_CONFIG)
  // 用 ref 保存最新 config，供 add 回调读取，避免 stale closure
  const configRef = useRef(config)
  useEffect(() => {
    configRef.current = config
  }, [config])

  const remove = useCallback((id: string) => {
    setItems((prev) => prev.filter((item) => item.id !== id))
  }, [])

  const setConfig = useCallback((patch: Partial<NotificationConfig>) => {
    setConfigState((prev) => ({ ...prev, ...patch }))
  }, [])

  const add = useCallback((params: DisplayNotificationParams) => {
    const { maxCache, position } = configRef.current
    const item: NotificationItem = {
      ...params,
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      createdAt: Date.now(),
    }
    setItems((prev) => {
      // vertical=bottom：新消息在视觉最下方，即数组末尾为最新
      // vertical=top：新消息在视觉最上方，即数组开头为最新
      const next =
        position.vertical === 'top' ? [item, ...prev] : [...prev, item]
      // 超出 maxCache 时裁剪最旧的一条
      return next.length > maxCache
        ? position.vertical === 'top'
          ? next.slice(0, maxCache)
          : next.slice(next.length - maxCache)
        : next
    })
  }, [])

  // 绑定/解绑模块级函数
  useEffect(() => {
    _displayNotification = add
    _setConfig = setConfig
    return () => {
      _displayNotification = null
      _setConfig = null
    }
  }, [add, setConfig])

  // 挂载控制台调试工具
  useEffect(() => {
    if (typeof window !== 'undefined') {
      ;(window as any).__notify = displayNotification
      ;(window as any).__notifyConfig = updateNotificationConfig
    }
    return () => {
      if (typeof window !== 'undefined') {
        delete (window as any).__notify
        delete (window as any).__notifyConfig
      }
    }
  }, [])

  const value = useMemo(
    () => ({ items, config, remove, setConfig }),
    [items, config, remove, setConfig],
  )

  return (
    <NotificationContext.Provider value={value}>
      {children}
    </NotificationContext.Provider>
  )
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

/** 在组件内订阅通知状态与操作。 */
export function useNotification(): NotificationContextValue {
  return useContext(NotificationContext)
}
