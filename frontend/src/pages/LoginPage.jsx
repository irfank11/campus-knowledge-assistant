import { ArrowLeft, CheckCircle2, Eye, EyeOff, FileText, KeyRound, Lock, Mail, MessageSquareText, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { authApi } from '../api/endpoints'
import Logo from '../components/Logo'
import { useAuth } from '../context/AuthContext'

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  // Forgot password modal / state
  const [isForgotMode, setIsForgotMode] = useState(false)
  const [forgotEmail, setForgotEmail] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [resetStep, setResetStep] = useState(1) // 1: enter email, 2: enter new password
  const [forgotMsg, setForgotMsg] = useState('')

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const user = await login(email, password)
      navigate(user.role === 'ADMIN' ? '/admin' : '/dashboard')
    } catch (err) {
      setError(err.response?.data?.detail || 'Login failed. Please check your credentials and try again.')
    } finally {
      setLoading(false)
    }
  }

  async function handleRequestReset(e) {
    e.preventDefault()
    setError('')
    setForgotMsg('')
    setLoading(true)
    try {
      const res = await authApi.forgotPassword(forgotEmail)
      setForgotMsg(res.data.message)
      if (res.data.reset_token) {
        setResetToken(res.data.reset_token)
        setResetStep(2)
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not process password reset request.')
    } finally {
      setLoading(false)
    }
  }

  async function handleResetPassword(e) {
    e.preventDefault()
    setError('')
    setForgotMsg('')
    setLoading(true)
    try {
      const res = await authApi.resetPassword(resetToken, newPassword)
      setForgotMsg(res.data.message)
      setTimeout(() => {
        setIsForgotMode(false)
        setResetStep(1)
        setPassword('')
        setForgotMsg('Password updated successfully! Please log in.')
      }, 1500)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to reset password. Token may have expired.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="public-shell">
      <div className="auth-hero">
        <div className="auth-hero-content">
          
          <div className="brand-row">
            <Logo size={30} />
            Campus Knowledge Assistant
          </div>
          <h1>Get instant, grounded answers about your college.</h1>
          <p>
            Ask about attendance rules, exam schedules, scholarships, hostel procedures, and placement
            records — answered directly from official college documents, with sources cited every time.
          </p>
          <div className="auth-hero-features">
            <div className="auth-hero-feature">
              <span className="feature-icon"><FileText size={15} /></span>
              Answers drawn from official college documents
            </div>
            <div className="auth-hero-feature">
              <span className="feature-icon"><MessageSquareText size={15} /></span>
              Every answer includes source & page citations
            </div>
            <div className="auth-hero-feature">
              <span className="feature-icon"><ShieldCheck size={15} /></span>
              Never invents rules, dates, or eligibility criteria
            </div>
          </div>
        </div>
      </div>

      <div className="auth-form-side">
        <div className="auth-card">
          <div className="brand-row-mobile">
            <Logo size={26} />
            Campus Knowledge Assistant
          </div>

          {!isForgotMode ? (
            <>
              <h2>Welcome back</h2>
              <div className="subtitle">Log in to continue to your dashboard</div>

              {forgotMsg && (
                <div style={{ display: 'flex', gap: 6, alignItems: 'center', color: 'var(--success)', background: 'var(--success-bg)', padding: '9px 12px', borderRadius: 8, fontSize: 13.5, marginBottom: 14 }}>
                  <CheckCircle2 size={16} />
                  {forgotMsg}
                </div>
              )}

              <form onSubmit={handleSubmit}>
                <div className="form-group">
                  <label>Email</label>
                  <div className="input-wrap">
                    <Mail size={16} />
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@college.edu"
                      required
                      autoFocus
                    />
                  </div>
                </div>
                <div className="form-group">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <label style={{ margin: 0 }}>Password</label>
                    <button
                      type="button"
                      style={{ background: 'none', border: 'none', color: 'var(--primary)', fontSize: 12.5, fontWeight: 500, cursor: 'pointer', padding: 0 }}
                      onClick={() => {
                        setIsForgotMode(true)
                        setError('')
                        setForgotMsg('')
                        setForgotEmail(email)
                      }}
                    >
                      Forgot password?
                    </button>
                  </div>
                  <div className="input-wrap">
                    <Lock size={16} />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      required
                    />
                    <button
                      type="button"
                      className="toggle-visibility"
                      onClick={() => setShowPassword((s) => !s)}
                      // tabIndex={-1}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  </div>
                </div>
                {error && <div className="error-text" style={{ marginBottom: 14 }}>{error}</div>}
                <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
                  {loading ? <span className="spinner" /> : null}
                  {loading ? 'Logging in...' : 'Log in'}
                </button>
              </form>

              <div className="auth-switch">
                Don't have an account? <Link to="/register">Create one</Link>
              </div>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={() => {
                  setIsForgotMode(false)
                  setError('')
                  setForgotMsg('')
                  setResetStep(1)
                }}
                className="icon-btn"
                style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginBottom: 14, color: 'var(--muted-text)', padding: 0 }}
              >
                <ArrowLeft size={16} /> Back to log in
              </button>

              <h2>Reset Password</h2>
              <div className="subtitle">
                {resetStep === 1
                  ? 'Enter your registered college email to receive reset instructions'
                  : 'Enter your new password below'}
              </div>

              {forgotMsg && (
                <div style={{ display: 'flex', gap: 6, alignItems: 'center', color: 'var(--success)', background: 'var(--success-bg)', padding: '9px 12px', borderRadius: 8, fontSize: 13, marginBottom: 14 }}>
                  <CheckCircle2 size={16} />
                  {forgotMsg}
                </div>
              )}

              {resetStep === 1 ? (
                <form onSubmit={handleRequestReset}>
                  <div className="form-group">
                    <label>College Email</label>
                    <div className="input-wrap">
                      <Mail size={16} />
                      <input
                        type="email"
                        value={forgotEmail}
                        onChange={(e) => setForgotEmail(e.target.value)}
                        placeholder="you@college.edu"
                        required
                        autoFocus
                      />
                    </div>
                  </div>
                  {error && <div className="error-text" style={{ marginBottom: 14 }}>{error}</div>}
                  <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
                    {loading ? <span className="spinner" /> : <KeyRound size={16} />}
                    {loading ? 'Sending link...' : 'Send Reset Link'}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleResetPassword}>
                  <div className="form-group">
                    <label>New Password (min 8 characters)</label>
                    <div className="input-wrap">
                      <Lock size={16} />
                      <input
                        type="password"
                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        placeholder="••••••••"
                        required
                        minLength={8}
                        autoFocus
                      />
                    </div>
                  </div>
                  {error && <div className="error-text" style={{ marginBottom: 14 }}>{error}</div>}
                  <button className="btn btn-primary" style={{ width: '100%' }} disabled={loading}>
                    {loading ? <span className="spinner" /> : <KeyRound size={16} />}
                    {loading ? 'Updating password...' : 'Update Password'}
                  </button>
                </form>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
