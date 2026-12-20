import client, { API_BASE_URL } from './client'

export const authApi = {
  register: (data) => client.post('/api/auth/register', data),
  registerAdmin: (data) => client.post('/api/auth/register-admin', data),
  login: (data) => client.post('/api/auth/login', data),
  me: () => client.get('/api/auth/me'),
  forgotPassword: (email) => client.post('/api/auth/forgot-password', { email }),
  resetPassword: (token, new_password) =>
    client.post('/api/auth/reset-password', { token, new_password }),
}

export const chatApi = {
  listConversations: () => client.get('/api/chat/conversations'),
  createConversation: (title) => client.post('/api/chat/conversations', { title }),
  getConversation: (id) => client.get(`/api/chat/conversations/${id}`),
  deleteConversation: (id) => client.delete(`/api/chat/conversations/${id}`),
  sendMessage: (conversationId, content) =>
    client.post(`/api/chat/conversations/${conversationId}/messages`, { content }),
  rateFeedback: (messageId, isHelpful) =>
    client.post(`/api/chat/messages/${messageId}/feedback`, { is_helpful: isHelpful }),
}

export const documentApi = {
  list: () => client.get('/api/documents'),
  stats: () => client.get('/api/documents/stats'),
  ocrStatus: () => client.get('/api/documents/ocr-status'),
  upload: (formData) =>
    client.post('/api/documents', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }),
  remove: (id) => client.delete(`/api/documents/${id}`),
  reprocess: (id) => client.post(`/api/documents/${id}/reprocess`),
  fetchFilePreview: async (id) => {
    const res = await client.get(`/api/documents/${id}/file`, { responseType: 'blob' })
    const rawMime = res.data.type || res.headers['content-type'] || 'application/octet-stream'
    const mimeType = rawMime.split(';')[0].trim().toLowerCase()
    const blob = res.data.type ? res.data : new Blob([res.data], { type: mimeType })
    return { url: URL.createObjectURL(blob), mimeType }
  },
  extractBlobError: async (err, fallback = 'Failed to load document preview') => {
    const data = err?.response?.data
    if (data instanceof Blob) {
      try {
        const text = await data.text()
        const parsed = JSON.parse(text)
        if (parsed?.detail) return parsed.detail
      } catch {
        // Ignore parse failure and fall back below.
      }
    }
    return data?.detail || fallback
  },
  fetchFileObjectUrl: async (id) => {
    const res = await client.get(`/api/documents/${id}/file`, { responseType: 'blob' })
    return URL.createObjectURL(res.data)
  },
}

export { API_BASE_URL }