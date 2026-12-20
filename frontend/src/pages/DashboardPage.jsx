
import {
  ExternalLink,
  FileText,
  MessageSquare,
  Search,
  Send,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { chatApi, documentApi } from '../api/endpoints'
import DocumentPreviewModal from '../components/DocumentPreviewModal'
import OnboardingTour from '../components/OnboardingTour'
import { useAuth } from '../context/AuthContext'

export default function DashboardPage() {
  const { user } = useAuth()
  const navigate = useNavigate()

  const [quickQuestion, setQuickQuestion] = useState('')
  const [recentDocs, setRecentDocs] = useState([])
  const [loadingDocs, setLoadingDocs] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [preview, setPreview] = useState(null)

  useEffect(() => {
    return () => {
      if (preview?.url) URL.revokeObjectURL(preview.url)
    }
  }, [preview])

  useEffect(() => {
    documentApi
      .list()
      .then((res) => {
        const approved = res.data
          .filter((d) => d.status === 'PROCESSED')
          .slice(0, 4)

        setRecentDocs(approved)
      })
      .catch((error) => {
        console.error('Failed to load documents:', error)
      })
      .finally(() => setLoadingDocs(false))
  }, [])

  async function startNewChat(initialQuery = '') {
    if (submitting) return

    setSubmitting(true)

    try {
      const res = await chatApi.createConversation(null)
      const convId = res.data.id

      if (initialQuery.trim()) {
        navigate(`/chat/${convId}?q=${encodeURIComponent(initialQuery.trim())}`)
      } else {
        navigate(`/chat/${convId}`)
      }
    } catch {
      navigate('/chat')
    } finally {
      setSubmitting(false)
    }
  }

  function handlePromptSubmit(e) {
    e.preventDefault()

    if (!quickQuestion.trim()) return

    startNewChat(quickQuestion)
  }

  async function handleOpenDoc(doc) {
    try {
      const { url, mimeType } = await documentApi.fetchFilePreview(doc.id)
      setPreview({ title: doc.title, url, mimeType })
    } catch (err) {
      const message = await documentApi.extractBlobError(err, 'Could not open document preview.')
      alert(message)
    }
  }

  return (
    <>
      <div className="topbar">
        <h1>Student Dashboard</h1>
      </div>

      <div className="page-body">
        <OnboardingTour />

        {/* Ask Anything Card */}
        <div
          className="card"
          style={{
            marginBottom: 24,
            padding: '24px 22px',
            background: 'linear-gradient(135deg, var(--surface) 0%, var(--surface-alt) 100%)',
            border: '1px solid var(--border)',
            position: 'relative',
            overflow: 'hidden',
          }}
        >
          <h2
            style={{
              marginTop: 0,
              marginBottom: 6,
              fontSize: 22,
              letterSpacing: '-0.02em',
            }}
          >
            Hello, {user?.name?.split(' ')[0] || 'Student'}! What would you like to know today?
          </h2>

          <p
            className="helper-text"
            style={{ fontSize: 13.5, marginBottom: 18, maxWidth: 640 }}
          >
            Search official college rules, notifications, exam circulars, and policies.
            Every answer is strictly grounded in uploaded administrative documents
            with exact page citations.
          </p>

          <form
            onSubmit={handlePromptSubmit}
            style={{ display: 'flex', gap: 10, maxWidth: 680 }}
          >
            <div className="input-wrap" style={{ flex: 1 }}>
              <Search size={18} />
              <input
                value={quickQuestion}
                onChange={(e) => setQuickQuestion(e.target.value)}
                placeholder="Ask about attendance percentage, exam dates, hostel rules, scholarships..."
                style={{ height: 46, fontSize: 14.5 }}
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={submitting || !quickQuestion.trim()}
              style={{
                height: 46,
                padding: '0 20px',
                display: 'flex',
                alignItems: 'center',
                gap: 8,
              }}
            >
              <span>Ask</span>
              <Send size={15} />
            </button>
          </form>

          <p
            style={{
              marginTop: 14,
              marginBottom: 0,
              fontSize: 13,
              color: 'var(--muted-text)',
              lineHeight: 1.6,
            }}
          >
            <strong style={{ color: 'var(--text)', fontWeight: 600 }}>
              What you can search:{' '}
            </strong>
            Semester exam timetables & grading policies, 75% mandatory attendance
            rules & medical leave, scholarships & fee concessions, hostel rules &
            gate passes, and campus placement drive eligibility.
          </p>
        </div>

        {/* Recent Official Circulars Card */}
        <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: 20 }}>
          <div className="card">
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: 14,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <FileText size={18} style={{ color: 'var(--primary)' }} />

                <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>
                  Recent Official Circulars
                </h3>
              </div>

              <span className="helper-text" style={{ fontSize: 12 }}>
                Official Docs &amp; Scans
              </span>
            </div>

            {loadingDocs ? (
              <div
                className="helper-text"
                style={{ padding: '24px 0', textAlign: 'center' }}
              >
                <span className="spinner" style={{ marginRight: 8 }} />
                Loading college documents...
              </div>
            ) : recentDocs.length === 0 ? (
              <div
                className="helper-text"
                style={{ padding: '16px 0', textAlign: 'center' }}
              >
                No documents uploaded yet.
              </div>
            ) : (
              <div
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 10,
                }}
              >
                {recentDocs.map((doc) => (
                  <div
                    key={doc.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '10px 12px',
                      background: 'var(--surface-alt)',
                      borderRadius: 10,
                      border: '1px solid var(--border)',
                      gap: 10,
                    }}
                  >
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <div
                        style={{
                          fontWeight: 600,
                          fontSize: 13.5,
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                        }}
                      >
                        {doc.title}
                      </div>

                      <div
                        style={{
                          display: 'flex',
                          gap: 8,
                          alignItems: 'center',
                          marginTop: 3,
                        }}
                      >
                        <span
                          style={{
                            fontSize: 11,
                            background: 'var(--surface-hover)',
                            padding: '2px 6px',
                            borderRadius: 4,
                            color: 'var(--muted-text)',
                            fontWeight: 500,
                          }}
                        >
                          {doc.category}
                        </span>

                        {doc.academic_year && (
                          <span
                            className="helper-text"
                            style={{ fontSize: 11 }}
                          >
                            {doc.academic_year}
                          </span>
                        )}
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                      <button
                        className="btn"
                        onClick={() =>
                          startNewChat(
                            `Tell me about the key rules and updates in "${doc.title}"`
                          )
                        }
                        style={{
                          padding: '6px 10px',
                          fontSize: 12,
                          background: 'var(--surface-hover)',
                        }}
                        title="Ask AI about this document"
                      >
                        <MessageSquare
                          size={13}
                          style={{ marginRight: 4 }}
                        />
                        Ask AI
                      </button>

                      <button
                        className="icon-btn"
                        onClick={() => handleOpenDoc(doc)}
                        title="View Official Document"
                        aria-label="View Document"
                      >
                        <ExternalLink size={15} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <DocumentPreviewModal preview={preview} onClose={() => setPreview(null)} />
    </>
  )
}












// import {
//   ArrowRight,
//   BookOpen,
//   CheckCircle2,
//   ExternalLink,
//   FileText,
//   MessageSquare,
//   MessageSquarePlus,
//   Search,
//   Send,
//   ShieldCheck,
// } from 'lucide-react'
// import { useEffect, useState } from 'react'
// import { useNavigate } from 'react-router-dom'
// import { chatApi, documentApi } from '../api/endpoints'
// import OnboardingTour from '../components/OnboardingTour'
// import { useAuth } from '../context/AuthContext'

// export default function DashboardPage() {
//   const { user } = useAuth()
//   const navigate = useNavigate()
//   const [quickQuestion, setQuickQuestion] = useState('')
//   const [recentDocs, setRecentDocs] = useState([])
//   const [recentChats, setRecentChats] = useState([])
//   const [loadingDocs, setLoadingDocs] = useState(true)
//   const [submitting, setSubmitting] = useState(false)

//   useEffect(() => {
//     // Load recent college documents
//     documentApi
//       .list()
//       .then((res) => {
//         const approved = res.data.filter((d) => d.status === 'PROCESSED').slice(0, 4)
//         setRecentDocs(approved)
//       })
//       .catch(() => {})
//       .finally(() => setLoadingDocs(false))

//     // Load recent conversations
//     chatApi
//       .listConversations()
//       .then((res) => {
//         setRecentChats(res.data.slice(0, 3))
//       })
//       .catch(() => {})
//   }, [])

//   async function startNewChat(initialQuery = '') {
//     if (submitting) return
//     setSubmitting(true)
//     try {
//       const res = await chatApi.createConversation(null)
//       const convId = res.data.id
//       if (initialQuery.trim()) {
//         navigate(`/chat/${convId}?q=${encodeURIComponent(initialQuery.trim())}`)
//       } else {
//         navigate(`/chat/${convId}`)
//       }
//     } catch {
//       navigate('/chat')
//     } finally {
//       setSubmitting(false)
//     }
//   }

//   function handlePromptSubmit(e) {
//     e.preventDefault()
//     if (!quickQuestion.trim()) return
//     startNewChat(quickQuestion)
//   }

//   async function handleOpenDoc(docId) {
//     try {
//       const url = await documentApi.fetchFileObjectUrl(docId)
//       window.open(url, '_blank')
//     } catch {
//       alert('Could not open document preview.')
//     }
//   }

//   return (
//     <>
//       <div className="topbar">
//         <h1>Student Dashboard</h1>
//       </div>

//       <div className="page-body">
//         <OnboardingTour />

//         {/* Hero Ask Anything Bar */}
//         <div
//           className="card"
//           style={{
//             marginBottom: 24,
//             padding: '24px 22px',
//             background: 'linear-gradient(135deg, var(--surface) 0%, var(--surface-alt) 100%)',
//             border: '1px solid var(--border)',
//             position: 'relative',
//             overflow: 'hidden',
//           }}
//         >
//           <h2 style={{ marginTop: 0, marginBottom: 6, fontSize: 22, letterSpacing: '-0.02em' }}>
//             Hello, {user?.name?.split(' ')[0] || 'Student'}! What would you like to know today?
//           </h2>
//           <p className="helper-text" style={{ fontSize: 13.5, marginBottom: 18, maxWidth: 640 }}>
//             Search official college rules, notifications, exam circulars, and policies. Every answer is strictly grounded in uploaded administrative documents with exact page citations.
//           </p>

//           <form onSubmit={handlePromptSubmit} style={{ display: 'flex', gap: 10, maxWidth: 680 }}>
//             <div className="input-wrap" style={{ flex: 1 }}>
//               <Search size={18} />
//               <input
//                 value={quickQuestion}
//                 onChange={(e) => setQuickQuestion(e.target.value)}
//                 placeholder="Ask about attendance percentage, exam dates, hostel rules, scholarships..."
//                 style={{ height: 46, fontSize: 14.5 }}
//               />
//             </div>
//             <button
//               type="submit"
//               className="btn btn-primary"
//               disabled={submitting || !quickQuestion.trim()}
//               style={{ height: 46, padding: '0 20px', display: 'flex', alignItems: 'center', gap: 8 }}
//             >
//               <span>Ask</span>
//               <Send size={15} />
//             </button>
//           </form>

//           {/* Short informative text about what students can search on the app */}
//           <p style={{ marginTop: 14, marginBottom: 0, fontSize: 13, color: 'var(--muted-text)', lineHeight: 1.6 }}>
//             <strong style={{ color: 'var(--text)', fontWeight: 600 }}>What you can search: </strong>
//             Semester exam timetables & grading policies, 75% mandatory attendance rules & medical leave, scholarships & fee concessions, hostel rules & gate passes, and campus placement drive eligibility.
//           </p>
//         </div>

//         {/* Two-Column Layout: Recent Documents & Recent Conversations */}
//         <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 20 }}>
//           {/* Recent College Documents Feed */}
//           <div className="card">
//             <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
//               <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
//                 <FileText size={18} style={{ color: 'var(--primary)' }} />
//                 <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Recent Official Circulars</h3>
//               </div>
//               <span className="helper-text" style={{ fontSize: 12 }}>Official PDFs</span>
//             </div>

//             {loadingDocs ? (
//               <div className="helper-text" style={{ padding: '24px 0', textAlign: 'center' }}>
//                 <span className="spinner" style={{ marginRight: 8 }} /> Loading college documents...
//               </div>
//             ) : recentDocs.length === 0 ? (
//               <div className="helper-text" style={{ padding: '16px 0', textAlign: 'center' }}>
//                 No documents uploaded yet.
//               </div>
//             ) : (
//               <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
//                 {recentDocs.map((doc) => (
//                   <div
//                     key={doc.id}
//                     style={{
//                       display: 'flex',
//                       alignItems: 'center',
//                       justifyContent: 'space-between',
//                       padding: '10px 12px',
//                       background: 'var(--surface-alt)',
//                       borderRadius: 10,
//                       border: '1px solid var(--border)',
//                       gap: 10,
//                     }}
//                   >
//                     <div style={{ minWidth: 0, flex: 1 }}>
//                       <div
//                         style={{
//                           fontWeight: 600,
//                           fontSize: 13.5,
//                           overflow: 'hidden',
//                           textOverflow: 'ellipsis',
//                           whiteSpace: 'nowrap',
//                         }}
//                       >
//                         {doc.title}
//                       </div>
//                       <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 3 }}>
//                         <span style={{ fontSize: 11, background: 'var(--surface-hover)', padding: '2px 6px', borderRadius: 4, color: 'var(--muted-text)', fontWeight: 500 }}>
//                           {doc.category}
//                         </span>
//                         {doc.academic_year && (
//                           <span className="helper-text" style={{ fontSize: 11 }}>{doc.academic_year}</span>
//                         )}
//                       </div>
//                     </div>

//                     <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
//                       <button
//                         className="btn"
//                         onClick={() => startNewChat(`Tell me about the key rules and updates in "${doc.title}"`)}
//                         style={{ padding: '6px 10px', fontSize: 12, background: 'var(--surface-hover)' }}
//                         title="Ask AI about this document"
//                       >
//                         <MessageSquare size={13} style={{ marginRight: 4 }} />
//                         Ask AI
//                       </button>
//                       <button
//                         className="icon-btn"
//                         onClick={() => handleOpenDoc(doc.id)}
//                         title="View Official PDF"
//                         aria-label="View PDF"
//                       >
//                         <ExternalLink size={15} />
//                       </button>
//                     </div>
//                   </div>
//                 ))}
//               </div>
//             )}
//           </div>

//           {/* Recent Conversations */}
//           <div className="card">
//             <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
//               <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
//                 <MessageSquare size={18} style={{ color: 'var(--primary)' }} />
//                 <h3 style={{ margin: 0, fontSize: 15, fontWeight: 700 }}>Your Recent Chats</h3>
//               </div>
//               <button
//                 className="btn btn-primary"
//                 onClick={() => startNewChat()}
//                 style={{ padding: '5px 10px', fontSize: 12, display: 'flex', alignItems: 'center', gap: 4 }}
//               >
//                 <MessageSquarePlus size={14} />
//                 New Chat
//               </button>
//             </div>

//             {recentChats.length === 0 ? (
//               <div style={{ padding: '24px 0', textAlign: 'center' }}>
//                 <BookOpen size={24} style={{ color: 'var(--muted-text)', marginBottom: 8 }} />
//                 <p className="helper-text" style={{ margin: 0 }}>No recent conversations found. Start a new chat to ask about college rules!</p>
//               </div>
//             ) : (
//               <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
//                 {recentChats.map((c) => (
//                   <div
//                     key={c.id}
//                     onClick={() => navigate(`/chat/${c.id}`)}
//                     style={{
//                       display: 'flex',
//                       alignItems: 'center',
//                       justifyContent: 'space-between',
//                       padding: '12px 14px',
//                       background: 'var(--surface-alt)',
//                       borderRadius: 10,
//                       border: '1px solid var(--border)',
//                       cursor: 'pointer',
//                       transition: 'border-color 0.15s ease',
//                     }}
//                     onMouseEnter={(e) => (e.currentTarget.style.borderColor = 'var(--primary)')}
//                     onMouseLeave={(e) => (e.currentTarget.style.borderColor = 'var(--border)')}
//                   >
//                     <div style={{ minWidth: 0, flex: 1 }}>
//                       <div
//                         style={{
//                           fontWeight: 600,
//                           fontSize: 13.5,
//                           overflow: 'hidden',
//                           textOverflow: 'ellipsis',
//                           whiteSpace: 'nowrap',
//                         }}
//                       >
//                         {c.title}
//                       </div>
//                       <div className="helper-text" style={{ fontSize: 11.5, marginTop: 2 }}>
//                         Click to resume discussion
//                       </div>
//                     </div>
//                     <ArrowRight size={15} style={{ color: 'var(--muted-text)', marginLeft: 8 }} />
//                   </div>
//                 ))}
//               </div>
//             )}

//             {/* Grounding Trust Badge */}
//             <div
//               style={{
//                 display: 'flex',
//                 alignItems: 'center',
//                 gap: 8,
//                 marginTop: 20,
//                 padding: '10px 12px',
//                 background: 'var(--surface-hover)',
//                 borderRadius: 8,
//                 fontSize: 12.5,
//                 color: 'var(--muted-text)',
//               }}
//             >
//               <ShieldCheck size={16} style={{ color: 'var(--primary)', flexShrink: 0 }} />
//               <span>All responses are verified and grounded in college circulars with citations.</span>
//             </div>
//           </div>
//         </div>
//       </div>
//     </>
//   )
// }
