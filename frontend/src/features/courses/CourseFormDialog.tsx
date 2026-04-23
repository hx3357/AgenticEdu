import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Modal } from '../../components/Modal'
import { useAuth } from '../auth/AuthContext'
import {
  createCourse,
  getCourseDetail,
  updateCourse,
  uploadCourseMaterials,
  uploadCourseThumbnail,
  type CourseCreatePayload,
} from '../../services/api/courses'
import { MATERIAL_ACCEPT, THUMBNAIL_ACCEPT } from './constants'
import type { Course } from '../../types/api'

interface CreateMode {
  mode: 'create'
  course?: undefined
}

interface EditMode {
  mode: 'edit'
  course: Course
}

type CourseFormDialogProps = (CreateMode | EditMode) & {
  open: boolean
  onClose: () => void
  onSaved: () => void
}

const EMPTY_FORM: CourseCreatePayload = {
  course_name: '',
  description: '',
  class_time: '',
  semester: '',
  department: '',
}

export function CourseFormDialog({ open, mode, course, onClose, onSaved }: CourseFormDialogProps) {
  const { token } = useAuth()
  const queryClient = useQueryClient()

  const [form, setForm] = useState<CourseCreatePayload>(
    mode === 'edit' && course
      ? {
          course_name: course.course_name,
          description: course.description ?? '',
          class_time: course.class_time ?? '',
          semester: course.semester ?? '',
          department: course.department ?? '',
        }
      : EMPTY_FORM,
  )
  const [thumbnail, setThumbnail] = useState<File | null>(null)
  const [materials, setMaterials] = useState<File[]>([])

  // 仅 edit 模式下拉取教材列表
  const courseId = mode === 'edit' ? (course?.course_id ?? '') : ''
  const { data: detailData } = useQuery({
    queryKey: ['courseDetail', courseId],
    queryFn: () => getCourseDetail(token!, courseId),
    enabled: open && mode === 'edit' && !!courseId && !!token,
  })
  const existingMaterials = detailData?.materials ?? []

  const createMutation = useMutation({
    mutationFn: () => createCourse(token!, form),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['courses'] })
      setForm(EMPTY_FORM)
      onSaved()
    },
  })

  const saveMeta = useMutation({
    mutationFn: () =>
      updateCourse(token!, courseId, {
        course_name: form.course_name,
        description: form.description,
        class_time: form.class_time,
        semester: form.semester,
        department: form.department,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['courses'] })
    },
  })

  const saveThumbnail = useMutation({
    mutationFn: () => uploadCourseThumbnail(token!, courseId, thumbnail!),
    onSuccess: async () => {
      setThumbnail(null)
      await queryClient.invalidateQueries({ queryKey: ['courses'] })
      await queryClient.invalidateQueries({ queryKey: ['courseDetail', courseId] })
    },
  })

  const saveMaterials = useMutation({
    mutationFn: () =>
      uploadCourseMaterials(token!, courseId, form.course_name, materials),
    onSuccess: async () => {
      setMaterials([])
      await queryClient.invalidateQueries({ queryKey: ['courses'] })
      await queryClient.invalidateQueries({ queryKey: ['courseDetail', courseId] })
    },
  })

  function field(key: keyof CourseCreatePayload) {
    return {
      value: form[key],
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        setForm((prev) => ({ ...prev, [key]: e.target.value })),
    }
  }

  const isCreate = mode === 'create'

  return (
    <Modal open={open} title={isCreate ? '新建课程' : '修改课程'} onClose={onClose}>
      <div className="form-grid">
        <input placeholder="课程名称" {...field('course_name')} />
        <input placeholder="上课时间" {...field('class_time')} />
        <input placeholder="学期" {...field('semester')} />
        <input placeholder="科系" {...field('department')} />
        <textarea placeholder="课程描述（将用于 system prompt）" {...field('description')} />
      </div>

      {isCreate ? (
        <button
          className="btn"
          style={{ marginTop: 12 }}
          onClick={() => createMutation.mutate()}
          disabled={createMutation.isPending}
        >
          {createMutation.isPending ? '创建中...' : '创建课程'}
        </button>
      ) : (
        <>
          <button
            className="btn"
            style={{ marginTop: 12 }}
            onClick={() => saveMeta.mutate()}
            disabled={saveMeta.isPending}
          >
            {saveMeta.isPending ? '保存中...' : '保存课程信息'}
          </button>

          {/* 缩略图上传 */}
          <div className="upload-line" style={{ marginTop: 16 }}>
            <label className="upload-label">
              更换缩略图
              <input
                type="file"
                accept={THUMBNAIL_ACCEPT}
                onChange={(e) => setThumbnail(e.target.files?.[0] ?? null)}
              />
            </label>
            {thumbnail && (
              <button
                className="btn btn-outline"
                onClick={() => saveThumbnail.mutate()}
                disabled={saveThumbnail.isPending}
              >
                {saveThumbnail.isPending ? '上传中...' : '上传缩略图'}
              </button>
            )}
          </div>

          {/* 已有教材列表 */}
          <div style={{ marginTop: 16 }}>
            <div className="muted" style={{ marginBottom: 6 }}>已上传教材</div>
            {existingMaterials.length === 0 ? (
              <div className="muted material-empty">尚未上传教材</div>
            ) : (
              <ul className="material-file-list">
                {existingMaterials.map((m) => (
                  <li key={m.id}>{m.file_name}</li>
                ))}
              </ul>
            )}
          </div>

          {/* 教材上传 */}
          <div className="upload-line" style={{ marginTop: 12 }}>
            <label className="upload-label">
              上传教材（PDF）
              <input
                type="file"
                accept={MATERIAL_ACCEPT}
                multiple
                onChange={(e) => setMaterials(Array.from(e.target.files ?? []))}
              />
            </label>
            {materials.length > 0 && (
              <button
                className="btn btn-outline"
                onClick={() => saveMaterials.mutate()}
                disabled={saveMaterials.isPending}
              >
                {saveMaterials.isPending
                  ? '上传中...'
                  : `上传 ${materials.length} 个文件`}
              </button>
            )}
          </div>
        </>
      )}
    </Modal>
  )
}
