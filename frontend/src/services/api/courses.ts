import type { Course } from '../../types/api'
import { apiRequest } from './client'

export interface CourseMaterial {
  id: number
  course_id: number
  file_name: string
  file_path: string
  status: string
  chunk_count: number
  created_at: string
}

export interface CourseCreatePayload {
  course_name: string
  description: string
  class_time: string
  semester: string
  department: string
}

export interface CourseUpdatePayload {
  course_name?: string
  description?: string
  class_time?: string
  semester?: string
  department?: string
}

export function listCourses(token: string) {
  return apiRequest<Course[]>('/courses', { token })
}

export function createCourse(token: string, payload: CourseCreatePayload) {
  return apiRequest<{ message: string; course: Course }>('/courses', {
    method: 'POST',
    token,
    body: payload,
  })
}

export function getCourseDetail(token: string, courseId: string) {
  return apiRequest<{ course: Course; materials: CourseMaterial[] }>(`/courses/${courseId}`, {
    token,
  })
}

export function updateCourse(token: string, courseId: string, payload: CourseUpdatePayload) {
  return apiRequest<{ message: string; course: Course }>(`/courses/${courseId}`, {
    method: 'PUT',
    token,
    body: payload,
  })
}

export async function uploadCourseMaterials(
  token: string,
  courseId: string,
  courseName: string,
  files: File[],
) {
  const formData = new FormData()
  formData.append('course_name', courseName)
  for (const file of files) {
    formData.append('files', file)
  }
  return apiRequest<{ message: string; processed_files: string[]; total_chunks: number }>(
    `/courses/${courseId}/upload`,
    {
      method: 'POST',
      token,
      formData,
    },
  )
}

export function deleteCourse(token: string, courseId: string) {
  return apiRequest<{ message: string }>(`/courses/${courseId}`, {
    method: 'DELETE',
    token,
  })
}

export function deleteCourseMaterial(token: string, courseId: string, materialId: number) {
  return apiRequest<{ message: string }>(`/courses/${courseId}/materials/${materialId}`, {
    method: 'DELETE',
    token,
  })
}

export async function uploadCourseThumbnail(token: string, courseId: string, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return apiRequest<{ message: string; thumbnail_path: string }>(`/courses/${courseId}/thumbnail`, {
    method: 'POST',
    token,
    formData,
  })
}
