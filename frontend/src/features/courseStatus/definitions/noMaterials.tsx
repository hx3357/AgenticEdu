import { registerStatus } from '../registry'
import { IconNoMaterials } from '../icons'

registerStatus({
  key: 'no_materials',
  label: '未上传教材',
  Icon: IconNoMaterials,
  callbacks: {
    beforeEnterChat: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'warning',
        title: '教材缺失',
        content: '该课程尚未上传教材，AI 助手将无法参考课程资料回答问题。',
      })
    },
    beforeEdit: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'warning',
        title: '教材缺失',
        content: '请上传教材。',
      })
    },
  },
})
