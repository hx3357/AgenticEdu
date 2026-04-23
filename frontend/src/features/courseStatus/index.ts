// 导入所有状态定义（副作用：触发 registerStatus）
import './definitions/missingDescription'
import './definitions/noMaterials'

export { registerStatus, getStatus, resolveStatuses, runStatusHook } from './registry'
export type { StatusDefinition, StatusHook, StatusContext } from './types'
