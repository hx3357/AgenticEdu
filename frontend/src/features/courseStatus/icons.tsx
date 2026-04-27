/** 课程状态 SVG 图标集合 */

export function IconMissingDescription({ size = 16 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* 文档轮廓 */}
      <rect x="2" y="1" width="10" height="13" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
      {/* 文本行（缺失状态用虚线表示） */}
      <line x1="4.5" y1="5" x2="9.5" y2="5" stroke="currentColor" strokeWidth="1.1" strokeDasharray="1.5 1" />
      <line x1="4.5" y1="7.5" x2="9.5" y2="7.5" stroke="currentColor" strokeWidth="1.1" strokeDasharray="1.5 1" />
      <line x1="4.5" y1="10" x2="7.5" y2="10" stroke="currentColor" strokeWidth="1.1" strokeDasharray="1.5 1" />
      {/* 警告角标 */}
      <circle cx="12" cy="12" r="3.5" fill="#f2994a" />
      <text x="12" y="14.2" textAnchor="middle" fontSize="5" fill="#fff" fontWeight="bold">!</text>
    </svg>
  )
}

export function IconNoMaterials({ size = 16 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* 书本轮廓 */}
      <path
        d="M2 3C2 2.44772 2.44772 2 3 2H8V14H3C2.44772 14 2 13.5523 2 13V3Z"
        stroke="currentColor"
        strokeWidth="1.2"
      />
      <path
        d="M8 2H13C13.5523 2 14 2.44772 14 3V13C14 13.5523 13.5523 14 13 14H8V2Z"
        stroke="currentColor"
        strokeWidth="1.2"
      />
      <line x1="8" y1="2" x2="8" y2="14" stroke="currentColor" strokeWidth="1.2" />
      {/* 禁止圆 */}
      <circle cx="12" cy="12" r="3.5" fill="#eb5757" />
      <line x1="9.5" y1="12" x2="14.5" y2="12" stroke="#fff" strokeWidth="1.4" />
    </svg>
  )
}

export function IconNoQuestionBank({ size = 16 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      {/* 答题卡/清单轮廓 */}
      <rect x="2" y="1.5" width="9" height="12.5" rx="1.2" stroke="currentColor" strokeWidth="1.2" />
      <line x1="4.2" y1="4.5" x2="6.2" y2="4.5" stroke="currentColor" strokeWidth="1" />
      <line x1="4.2" y1="7" x2="6.2" y2="7" stroke="currentColor" strokeWidth="1" />
      <line x1="4.2" y1="9.5" x2="5.2" y2="9.5" stroke="currentColor" strokeWidth="1" />
      <circle cx="6.2" cy="4.5" r="0.7" fill="currentColor" />
      <circle cx="6.2" cy="7" r="0.7" fill="currentColor" />
      {/* 空/未填提示 */}
      <line x1="4.2" y1="11" x2="8.2" y2="11" stroke="currentColor" strokeWidth="0.9" strokeDasharray="1.2 1" />
      <circle cx="12" cy="12" r="3.5" fill="#f2994a" />
      <text x="12" y="14.2" textAnchor="middle" fontSize="5" fill="#fff" fontWeight="bold">
        ?
      </text>
    </svg>
  )
}
