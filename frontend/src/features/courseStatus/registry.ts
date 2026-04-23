import type { StatusDefinition, StatusHook, StatusContext } from './types'

const _registry = new Map<string, StatusDefinition>()

/** 注册一条状态定义。key 重复时覆盖并 warn。 */
export function registerStatus(def: StatusDefinition): void {
  if (_registry.has(def.key)) {
    console.warn(`[CourseStatus] key "${def.key}" already registered, overwriting.`)
  }
  _registry.set(def.key, def)
}

/** 按 key 查询定义，不存在返回 undefined。 */
export function getStatus(key: string): StatusDefinition | undefined {
  return _registry.get(key)
}

/**
 * 将 flags 数组解析为对应定义列表。
 * 未注册的 key 静默过滤并打印 console.warn。
 */
export function resolveStatuses(flags: string[] = []): StatusDefinition[] {
  return flags.flatMap((key) => {
    const def = _registry.get(key)
    if (!def) {
      console.warn(`[CourseStatus] unknown status flag "${key}", skipping.`)
      return []
    }
    return [def]
  })
}

/**
 * 对给定 flags 中所有命中指定 hook 的定义串行触发回调。
 * 多状态叠加时依次弹出提示。
 */
export function runStatusHook(
  flags: string[] = [],
  hook: StatusHook,
  ctx: StatusContext,
): void {
  const defs = resolveStatuses(flags)
  for (const def of defs) {
    def.callbacks?.[hook]?.(ctx)
  }
}
