import { registerStatus } from '../registry'
import { IconMissingDescription } from '../icons'

registerStatus({
  key: 'missing_description',
  label: '未填写课程描述',
  Icon: IconMissingDescription,
  callbacks: {
    beforeEnterChat: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'warning',
        title: '课程描述缺失',
        content: '请先填写课程描述，以便 AI 助手正确理解课程背景。',
      })
    },
    beforeEdit: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'warning',
        title: '课程描述缺失',
        content: '请填写课程描述。',
      })
    },
  },
})
