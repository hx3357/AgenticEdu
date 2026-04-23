export type NotificationType = 'info' | 'warning' | 'error'

export interface DisplayNotificationParams {
  /** 调用者类名，debug 模式下显示 */
  caller?: string
  type: NotificationType
  title: string
  content: string
}

export interface NotificationItem extends DisplayNotificationParams {
  /** 内部唯一标识 */
  id: string
  createdAt: number
}

export interface NotificationConfig {
  /** 自动消失时间 ms，0 = 不自动消失 */
  duration: number
  /** 队列最大缓存条数 */
  maxCache: number
  /** 最多同屏显示条数，须 ≤ maxCache */
  maxVisible: number
  position: {
    horizontal: 'left' | 'center' | 'right'
    vertical: 'top' | 'bottom'
  }
  /** CSS 过渡动画时长 ms */
  animationDuration: number
}

export const DEFAULT_NOTIFICATION_CONFIG: NotificationConfig = {
  duration: 4000,
  maxCache: 20,
  maxVisible: 3,
  position: { horizontal: 'right', vertical: 'bottom' },
  animationDuration: 300,
}
