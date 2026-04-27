import { registerStatus } from '../registry'
import { IconNoQuestionBank } from '../icons'

registerStatus({
  key: 'no_question_bank',
  label: '未设置课程题库',
  Icon: IconNoQuestionBank,
  callbacks: {
    beforeEnterChat: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'warning',
        title: '课程题库未就绪',
        content: '该课程尚未配置题库或题量为空，请先在「课程编辑」中上传或导入题目，否则测验与检索题目相关能力将不可用。',
      })
    },
    beforeEdit: ({ course, userId, notify }) => {
      if (userId !== course.teacher_id) return
      notify({
        type: 'info',
        title: '可在此配置题库',
        content: '保存课程信息后，可打开「管理题库」添加题单与题目。',
      })
    },
  },
})
