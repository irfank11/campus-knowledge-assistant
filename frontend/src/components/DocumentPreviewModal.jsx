import { ExternalLink, X } from 'lucide-react'
import { useEffect } from 'react'

export default function DocumentPreviewModal({ preview, onClose }) {
  useEffect(() => {
    if (!preview) return
    function onKeyDown(e) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [preview, onClose])

  if (!preview) return null

  const isImage = preview.mimeType?.startsWith('image/')
  const iframeSrc =
    !isImage && preview.pageNumber ? `${preview.url}#page=${preview.pageNumber}` : preview.url
  const openUrl = iframeSrc

  return (
    <div
      onClick={onClose}
      className="preview-modal-backdrop"
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.55)',
        zIndex: 100,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: 24,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="preview-modal-card"
        style={{
          background: 'var(--surface)',
          borderRadius: 14,
          width: '100%',
          maxWidth: 880,
          height: '85vh',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
          boxShadow: 'var(--shadow-lg)',
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
            padding: '14px 18px',
            borderBottom: '1px solid var(--border)',
          }}
        >
          <div
            style={{
              fontWeight: 700,
              fontSize: 14.5,
              overflow: 'hidden',
              textOverflow: 'ellipsis',
              whiteSpace: 'nowrap',
            }}
          >
            {preview.title}
            {preview.pageNumber && !isImage ? ` — Page ${preview.pageNumber}` : ''}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
            <a
              href={openUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="icon-btn"
              title="Open in new tab"
              aria-label="Open in new tab"
            >
              <ExternalLink size={16} />
            </a>
            <button className="icon-btn" onClick={onClose} aria-label="Close preview" title="Close">
              <X size={18} />
            </button>
          </div>
        </div>
        {isImage ? (
          <div
            style={{
              flex: 1,
              overflow: 'auto',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              padding: 16,
              background: 'var(--surface-alt)',
            }}
          >
            <img
              src={preview.url}
              alt={preview.title}
              style={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain', borderRadius: 6 }}
            />
          </div>
        ) : (
          <iframe src={iframeSrc} title={preview.title} style={{ flex: 1, border: 'none' }} />
        )}
      </div>
    </div>
  )
}
