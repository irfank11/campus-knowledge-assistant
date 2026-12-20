import { CheckCircle2, FileUp, Image as ImageIcon, ScanText, UploadCloud } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { documentApi } from '../api/endpoints'

const CATEGORIES = [
  'ACADEMIC',
  'EXAMINATION',
  'ADMISSION',
  'SCHOLARSHIP',
  'HOSTEL',
  'PLACEMENT',
  'DEPARTMENT',
  'GENERAL',
]

const ACCEPTED_FILE_TYPES =
  '.pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,application/pdf,image/jpeg,image/png,image/webp,image/bmp,image/tiff'

const ALLOWED_EXTENSIONS = ['.pdf', '.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff']

function getFileExtension(name = '') {
  const dot = name.lastIndexOf('.')
  return dot >= 0 ? name.slice(dot).toLowerCase() : ''
}

function isImageFile(file) {
  if (!file) return false
  if (file.type?.startsWith('image/')) return true
  const ext = getFileExtension(file.name)
  return ext !== '.pdf' && ALLOWED_EXTENSIONS.includes(ext)
}

export default function AdminUploadPage() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [category, setCategory] = useState('GENERAL')
  const [department, setDepartment] = useState('')
  const [academicYear, setAcademicYear] = useState('')
  const [file, setFile] = useState(null)
  const [previewUrl, setPreviewUrl] = useState(null)
  const [ocrStatus, setOcrStatus] = useState(null)
  const [error, setError] = useState('')
  const [uploading, setUploading] = useState(false)
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    documentApi
      .ocrStatus()
      .then((res) => setOcrStatus(res.data))
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!file || !isImageFile(file)) {
      setPreviewUrl(null)
      return
    }
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function handleFileChange(e) {
    const selected = e.target.files?.[0]
    if (!selected) {
      setFile(null)
      return
    }
    const ext = getFileExtension(selected.name)
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setError('Unsupported file format. Choose a PDF, JPG, JPEG, PNG, WEBP, BMP, or TIFF file.')
      setFile(null)
      e.target.value = ''
      return
    }
    setError('')
    setFile(selected)
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    if (!file) {
      setError('Please choose a PDF or image file')
      return
    }

    const formData = new FormData()
    formData.append('title', title)
    formData.append('description', description)
    formData.append('category', category)
    formData.append('department', department)
    formData.append('academic_year', academicYear)
    formData.append('file', file)

    setUploading(true)
    try {
      await documentApi.upload(formData)
      setSuccess(true)
      setTimeout(() => navigate('/admin/documents'), 900)
    } catch (err) {
      setError(err.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  const selectedIsImage = isImageFile(file)
  const ocrEngineLabel =
    ocrStatus?.active_engine === 'pymupdf'
      ? 'PyMuPDF + Tesseract OCR'
      : ocrStatus?.active_engine === 'tesseract'
        ? 'Tesseract OCR'
        : ocrStatus?.active_engine === 'gemini'
          ? 'Gemini Vision OCR'
          : ocrStatus?.active_engine === 'disabled'
            ? 'Disabled'
            : ocrStatus
              ? 'Not configured'
              : null

  return (
    <>
      <div className="topbar">
        <h1>Upload Document</h1>
      </div>
      <div className="page-body">
        <form className="card" style={{ maxWidth: 520 }} onSubmit={handleSubmit}>
          <div className="form-group">
            <label>Title</label>
            <input value={title} onChange={(e) => setTitle(e.target.value)} required />
          </div>
          <div className="form-group">
            <label>Description</label>
            <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="form-group">
            <label>Category</label>
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label>Department (optional)</label>
            <input value={department} onChange={(e) => setDepartment(e.target.value)} />
          </div>
          <div className="form-group">
            <label>Academic Year (optional)</label>
            <input placeholder="2025-26" value={academicYear} onChange={(e) => setAcademicYear(e.target.value)} />
          </div>
          <div className="form-group">
            <label>Document or Image File</label>
            <label
              htmlFor="document-upload"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                padding: '14px 16px',
                border: '1.5px dashed var(--border)',
                borderRadius: 10,
                cursor: 'pointer',
                background: 'var(--surface-alt)',
                fontWeight: 500,
                fontSize: 13.5,
                color: file ? 'var(--text)' : 'var(--muted-text)',
              }}
            >
              {selectedIsImage ? (
                <ImageIcon size={18} style={{ flexShrink: 0 }} />
              ) : (
                <FileUp size={18} style={{ flexShrink: 0 }} />
              )}
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {file ? file.name : 'Click to choose a PDF, scanned PDF, JPG, PNG, WEBP, BMP, or TIFF'}
              </span>
            </label>
            <input
              id="document-upload"
              type="file"
              accept={ACCEPTED_FILE_TYPES}
              onChange={handleFileChange}
              required
              style={{ display: 'none' }}
            />
            <div
              className="helper-text"
              style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 8, fontSize: 12 }}
            >
              <ScanText size={14} style={{ flexShrink: 0 }} />
              <span>
                Scanned PDFs and images are processed automatically with OCR
                {ocrEngineLabel ? ` (active engine: ${ocrEngineLabel})` : ''}.
              </span>
            </div>
            {previewUrl && (
              <div
                style={{
                  marginTop: 10,
                  borderRadius: 8,
                  overflow: 'hidden',
                  border: '1px solid var(--border)',
                  background: 'var(--surface-alt)',
                  maxHeight: 200,
                  display: 'flex',
                  justifyContent: 'center',
                }}
              >
                <img
                  src={previewUrl}
                  alt="Selected document preview"
                  style={{ maxWidth: '100%', maxHeight: 200, objectFit: 'contain' }}
                />
              </div>
            )}
          </div>

          {error && <div className="error-text" style={{ marginBottom: 14 }}>{error}</div>}
          {success && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                color: 'var(--success)',
                background: 'var(--success-bg)',
                padding: '8px 11px',
                borderRadius: 8,
                marginBottom: 14,
                fontSize: 13.5,
              }}
            >
              <CheckCircle2 size={15} />
              Uploaded. Processing (including OCR if needed) has started in the background.
            </div>
          )}

          <button className="btn btn-primary" disabled={uploading}>
            {uploading ? <span className="spinner" /> : <UploadCloud size={16} />}
            {uploading ? 'Uploading...' : 'Upload'}
          </button>
        </form>
      </div>
    </>
  )
}
