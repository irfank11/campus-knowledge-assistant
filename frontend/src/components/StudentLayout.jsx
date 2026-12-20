import {
  ChevronRight,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquarePlus,
  Moon,
  Shield,
  Sun,
  Trash2,
  User as UserIcon,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useNavigate, useParams } from 'react-router-dom'
import { chatApi } from '../api/endpoints'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import Logo from './Logo'

export default function StudentLayout() {
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()
  const { conversationId } = useParams()
  const [conversations, setConversations] = useState([])
  const [mobileOpen, setMobileOpen] = useState(false)
  const [isHovered, setIsHovered] = useState(false)
  const hoverTimeoutRef = useRef(null)

  function handleMouseEnter() {
    if (hoverTimeoutRef.current) clearTimeout(hoverTimeoutRef.current)
    setIsHovered(true)
  }

  function handleMouseLeave() {
    hoverTimeoutRef.current = setTimeout(() => {
      setIsHovered(false)
    }, 250)
  }

  function closeAll() {
    if (hoverTimeoutRef.current) clearTimeout(hoverTimeoutRef.current)
    setIsHovered(false)
    setMobileOpen(false)
  }

  useEffect(() => {
    return () => {
      if (hoverTimeoutRef.current) clearTimeout(hoverTimeoutRef.current)
    }
  }, [])

  async function loadConversations() {
    const res = await chatApi.listConversations()
    setConversations(res.data)
  }

  useEffect(() => {
    loadConversations()
  }, [conversationId])

  async function handleNewChat() {
    const res = await chatApi.createConversation(null)
    setConversations((prev) => [res.data, ...prev])
    navigate(`/chat/${res.data.id}`)
    closeAll()
  }

  async function handleDelete(id, e) {
    e.preventDefault()
    e.stopPropagation()
    if (!window.confirm('Delete this conversation?')) return
    await chatApi.deleteConversation(id)
    setConversations((prev) => prev.filter((c) => c.id !== id))
    if (String(id) === conversationId) navigate('/chat')
  }

  const initials = (user?.name || '?').split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()

  return (
    <div className="app-shell">
      {/* Left border indicator rail & peek pull-tab */}
      <div
        className="sidebar-edge-rail"
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
      >
        <div className="sidebar-rail-accent" />
        <button
          className="sidebar-peek-tab"
          onClick={() => setIsHovered((prev) => !prev)}
          aria-label="Expand menu"
          title="Hover or click to open menu"
        >
          <ChevronRight size={14} />
        </button>
      </div>
      <button
        className="corner-menu-trigger"
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        onClick={() => setIsHovered((prev) => !prev)}
        aria-label="Toggle menu"
        title="Menu (hover or click)"
      >
        <Menu size={18} />
      </button>

      <div className="mobile-topbar">
        <button className="icon-btn" onClick={() => setMobileOpen(true)} aria-label="Open menu">
          <Menu size={20} />
        </button>
        <div className="sidebar-brand" style={{ padding: 0 }}>
          <Logo size={22} />
          Campus Assistant
        </div>
        <button className="icon-btn" onClick={toggleTheme} aria-label="Toggle theme">
          {theme === 'light' ? <Moon size={18} /> : <Sun size={18} />}
        </button>
      </div>

      <div className={`sidebar-overlay ${mobileOpen ? 'open' : ''}`} onClick={closeAll} />

      <aside
        className={`sidebar ${mobileOpen ? 'open' : ''} ${isHovered ? 'hover-expanded' : ''}`}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
      >
        <div className="sidebar-brand">
          <Logo size={24} />
          Campus Assistant
          <button
            className="icon-btn"
            style={{ marginLeft: 'auto' }}
            onClick={closeAll}
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <button className="sidebar-link primary-action" onClick={handleNewChat}>
          <MessageSquarePlus size={17} />
          New Chat
        </button>
        <NavLink to="/dashboard" className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`} onClick={closeAll}>
          <LayoutDashboard size={17} />
          Dashboard
        </NavLink>
        <NavLink to="/profile" className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`} onClick={closeAll}>
          <UserIcon size={17} />
          Profile
        </NavLink>
        {user?.role === 'ADMIN' && (
          <NavLink to="/admin" className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`} onClick={closeAll}>
            <Shield size={17} />
            Admin Panel
          </NavLink>
        )}

        <div className="sidebar-section-title">Conversations</div>
        <div className="conversation-list">
          {conversations.length === 0 && (
            <div className="helper-text" style={{ padding: '4px 11px' }}>No conversations yet</div>
          )}
          {conversations.map((c) => (
            <NavLink
              key={c.id}
              to={`/chat/${c.id}`}
              className={({ isActive }) => `conversation-item ${isActive ? 'active' : ''}`}
              onClick={closeAll}
            >
              <span className="conversation-title">{c.title}</span>
              <button className="icon-btn" onClick={(e) => handleDelete(c.id, e)} title="Delete conversation">
                <Trash2 size={14} />
              </button>
            </NavLink>
          ))}
        </div>

        <div className="sidebar-footer">
          <button className="sidebar-link" onClick={toggleTheme}>
            {theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
            {theme === 'light' ? 'Dark theme' : 'Light theme'}
          </button>
          <div className="sidebar-user">
            <div className="avatar">{initials}</div>
            <div style={{ overflow: 'hidden' }}>
              <div style={{ fontSize: 13, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {user?.name}
              </div>
              <div className="helper-text">Student</div>
            </div>
          </div>
          <button className="sidebar-link" onClick={logout}>
            <LogOut size={17} />
            Logout
          </button>
        </div>
      </aside>

      <div className="main-content">
        <Outlet />
      </div>
    </div>
  )
}
