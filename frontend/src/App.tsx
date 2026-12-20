import { useEffect, useState, type FormEvent } from 'react'
import {
  BriefcaseBusiness,
  Building2,
  Check,
  CloudUpload,
  LogOut,
  Search,
  Trash2,
  UserRound,
} from 'lucide-react'
import { api, type Job, type JobSearchResponse, type JobSource, type ProfileDraft, type ProfileResponse } from './api'
import './App.css'

const emptyDraft: ProfileDraft = {
  full_name: null,
  email: null,
  phone: null,
  location: null,
  professional_summary: null,
  skills: [],
  education: [],
  work_experience: [],
  projects: [],
  certifications: [],
}

const arrayKeys = ['skills', 'education', 'work_experience', 'projects', 'certifications'] as const

function extractedValue(value: unknown): unknown {
  if (value && typeof value === 'object' && 'value' in value) return (value as { value: unknown }).value
  return value
}

function draftFromProfile(profile: ProfileResponse): ProfileDraft {
  const data = profile.data
  const draft: ProfileDraft = { ...emptyDraft }
  for (const key of ['full_name', 'email', 'phone', 'location', 'professional_summary'] as const) {
    const value = extractedValue(data[key])
    if (typeof value === 'string') draft[key] = value
  }
  for (const key of arrayKeys) {
    const value = data[key]
    draft[key] = Array.isArray(value)
      ? value.map(extractedValue).filter((item): item is string => typeof item === 'string')
      : []
  }
  return draft
}

function App() {
  const [token, setToken] = useState(() => localStorage.getItem('job-agent-token') || '')
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [activeTab, setActiveTab] = useState<'profile' | 'sources' | 'jobs'>('profile')
  const [profile, setProfile] = useState<ProfileDraft>(emptyDraft)
  const [profileConfirmed, setProfileConfirmed] = useState(false)
  const [profileFilename, setProfileFilename] = useState<string | null>(null)
  const [resumeFile, setResumeFile] = useState<File | null>(null)
  const [sources, setSources] = useState<JobSource[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [query, setQuery] = useState('')
  const [location, setLocation] = useState('')
  const [sourceProvider, setSourceProvider] = useState<'greenhouse' | 'lever'>('greenhouse')
  const [boardToken, setBoardToken] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [region, setRegion] = useState<'global' | 'eu'>('global')
  const [searchSummary, setSearchSummary] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!token) return
    void refreshData()
  }, [token])

  async function refreshData() {
    setError('')
    try {
      const [profileResponse, sourceResponse, jobResponse] = await Promise.all([
        api<ProfileResponse>('/profiles/me', {}, token).catch(() => null),
        api<JobSource[]>('/job-sources', {}, token),
        api<Job[]>('/jobs', {}, token),
      ])
      if (profileResponse) {
        setProfile(draftFromProfile(profileResponse))
        setProfileConfirmed(profileResponse.confirmed)
        setProfileFilename(profileResponse.source_filename)
      } else {
        setProfile(emptyDraft)
        setProfileConfirmed(false)
      }
      setSources(sourceResponse)
      setJobs(jobResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load account data')
    }
  }

  function onAuthSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    void (async () => {
      try {
        if (authMode === 'register') {
          await api('/auth/register', { method: 'POST', body: JSON.stringify({ email, password }) })
        }
        const body = new URLSearchParams({ username: email, password })
        const result = await api<{ access_token: string }>('/auth/token', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body,
        })
        localStorage.setItem('job-agent-token', result.access_token)
        setToken(result.access_token)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Authentication failed')
      } finally {
        setBusy(false)
      }
    })()
  }

  function logout() {
    localStorage.removeItem('job-agent-token')
    setToken('')
    setJobs([])
    setSources([])
  }

  async function uploadResume(event: FormEvent) {
    event.preventDefault()
    if (!resumeFile) return
    setBusy(true)
    setError('')
    try {
      const form = new FormData()
      form.append('file', resumeFile)
      const response = await api<ProfileResponse>('/profiles/me/resume', { method: 'POST', body: form }, token)
      setProfile(draftFromProfile(response))
      setProfileConfirmed(false)
      setProfileFilename(response.source_filename)
      setActiveTab('profile')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Resume upload failed')
    } finally {
      setBusy(false)
    }
  }

  async function saveProfile(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const response = await api<ProfileResponse>('/profiles/me', {
        method: 'PUT',
        body: JSON.stringify(profile),
      }, token)
      setProfile(draftFromProfile(response))
      setProfileConfirmed(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save profile')
    } finally {
      setBusy(false)
    }
  }

  async function addSource(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api<JobSource>('/job-sources', {
        method: 'POST',
        body: JSON.stringify({ provider: sourceProvider, board_token: boardToken, company_name: companyName, region }),
      }, token)
      setBoardToken('')
      setCompanyName('')
      await refreshData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add job board')
    } finally {
      setBusy(false)
    }
  }

  async function removeSource(id: string) {
    setBusy(true)
    setError('')
    try {
      await api(`/job-sources/${id}`, { method: 'DELETE' }, token)
      await refreshData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not remove job board')
    } finally {
      setBusy(false)
    }
  }

  function onSearchSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setSearchSummary('')
    void (async () => {
      try {
        const response = await api<JobSearchResponse>('/jobs/search', {
          method: 'POST',
          body: JSON.stringify({ query: query || null, location: location || null, limit: 50 }),
        }, token)
        setJobs(response.jobs)
        setSearchSummary(`${response.matched} matches from ${response.scanned} listings scanned`)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Job search failed')
      } finally {
        setBusy(false)
      }
    })()
  }

  if (!token) {
    return (
      <main className="auth-page">
        <section className="auth-mark">
          <div className="brand-mark"><BriefcaseBusiness size={20} /></div>
          <span>Job Agent</span>
        </section>
        <section className="auth-panel">
          <div>
            <p className="eyebrow">Approval-first workspace</p>
            <h1>{authMode === 'login' ? 'Welcome back' : 'Create your workspace'}</h1>
            <p className="auth-copy">Keep your profile, job sources, and application decisions in one place.</p>
          </div>
          <form className="auth-form" onSubmit={onAuthSubmit}>
            <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
            <label>Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={authMode === 'register' ? 12 : 1} required /></label>
            {error && <div className="error-message">{error}</div>}
            <button className="primary-button" disabled={busy}>{busy ? 'Please wait...' : authMode === 'login' ? 'Sign in' : 'Create account'}</button>
          </form>
          <button className="text-button" onClick={() => { setAuthMode(authMode === 'login' ? 'register' : 'login'); setError('') }}>
            {authMode === 'login' ? 'New here? Create an account' : 'Already registered? Sign in'}
          </button>
        </section>
      </main>
    )
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><BriefcaseBusiness size={18} /></div><span>Job Agent</span></div>
        <nav>
          <button className={activeTab === 'profile' ? 'nav-item active' : 'nav-item'} onClick={() => setActiveTab('profile')}><UserRound size={18} />Profile</button>
          <button className={activeTab === 'sources' ? 'nav-item active' : 'nav-item'} onClick={() => setActiveTab('sources')}><Building2 size={18} />Job boards<span className="count">{sources.length}</span></button>
          <button className={activeTab === 'jobs' ? 'nav-item active' : 'nav-item'} onClick={() => setActiveTab('jobs')}><BriefcaseBusiness size={18} />Discover<span className="count">{jobs.length}</span></button>
        </nav>
        <button className="logout-button" onClick={logout}><LogOut size={17} />Sign out</button>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Workspace</p>
            <h1>{activeTab === 'profile' ? 'Candidate profile' : activeTab === 'sources' ? 'Job sources' : 'Discover jobs'}</h1>
          </div>
          {profileConfirmed && <span className="status-pill"><Check size={14} />Profile confirmed</span>}
        </header>

        {error && <div className="error-banner">{error}</div>}

        {activeTab === 'profile' && (
          <div className="content-grid profile-grid">
            <section className="panel">
              <div className="panel-heading"><div><p className="section-kicker">Resume intake</p><h2>Upload resume</h2></div></div>
              <form className="upload-form" onSubmit={uploadResume}>
                <label className="drop-zone"><CloudUpload size={24} /><strong>{resumeFile?.name || 'Choose PDF or DOCX'}</strong><span>Maximum 8 MB</span><input type="file" accept=".pdf,.docx" onChange={(event) => setResumeFile(event.target.files?.[0] || null)} /></label>
                <button className="primary-button" disabled={!resumeFile || busy}>Extract profile</button>
              </form>
              {profileFilename && <p className="source-file">Source: {profileFilename}</p>}
            </section>

            <section className="panel profile-panel">
              <div className="panel-heading"><div><p className="section-kicker">Verified facts</p><h2>Profile details</h2></div></div>
              <form className="profile-form" onSubmit={saveProfile}>
                <div className="field-grid">
                  <label>Full name<input value={profile.full_name || ''} onChange={(event) => setProfile({ ...profile, full_name: event.target.value || null })} /></label>
                  <label>Email<input type="email" value={profile.email || ''} onChange={(event) => setProfile({ ...profile, email: event.target.value || null })} /></label>
                  <label>Phone<input value={profile.phone || ''} onChange={(event) => setProfile({ ...profile, phone: event.target.value || null })} /></label>
                  <label>Location<input value={profile.location || ''} onChange={(event) => setProfile({ ...profile, location: event.target.value || null })} /></label>
                </div>
                <label>Professional summary<textarea rows={4} value={profile.professional_summary || ''} onChange={(event) => setProfile({ ...profile, professional_summary: event.target.value || null })} /></label>
                {arrayKeys.map((key) => (
                  <label key={key}>{key.replaceAll('_', ' ').replace(/\b\w/g, (character) => character.toUpperCase())}<textarea rows={3} value={profile[key].join('\n')} onChange={(event) => setProfile({ ...profile, [key]: event.target.value.split('\n').map((item) => item.trim()).filter(Boolean) })} /></label>
                ))}
                <button className="primary-button" disabled={busy}><Check size={16} />Confirm profile</button>
              </form>
            </section>
          </div>
        )}

        {activeTab === 'sources' && (
          <div className="content-grid sources-grid">
            <section className="panel">
              <div className="panel-heading"><div><p className="section-kicker">Permitted adapters</p><h2>Add a company board</h2></div></div>
              <form className="source-form" onSubmit={addSource}>
                <label>Provider<select value={sourceProvider} onChange={(event) => setSourceProvider(event.target.value as 'greenhouse' | 'lever')}><option value="greenhouse">Greenhouse</option><option value="lever">Lever</option></select></label>
                <label>Board token<input value={boardToken} onChange={(event) => setBoardToken(event.target.value)} placeholder="acme" required /></label>
                <label>Company name<input value={companyName} onChange={(event) => setCompanyName(event.target.value)} placeholder="Acme" required /></label>
                {sourceProvider === 'lever' && <label>Region<select value={region} onChange={(event) => setRegion(event.target.value as 'global' | 'eu')}><option value="global">Global</option><option value="eu">European Union</option></select></label>}
                <button className="primary-button" disabled={busy}>Add board</button>
              </form>
            </section>
            <section className="panel list-panel">
              <div className="panel-heading"><div><p className="section-kicker">Configured</p><h2>{sources.length} job boards</h2></div></div>
              {sources.length === 0 ? <div className="empty-state"><Building2 size={28} /><p>No boards configured yet.</p></div> : <div className="source-list">{sources.map((source) => <article className="source-row" key={source.id}><div className="source-icon">{source.provider === 'greenhouse' ? 'G' : 'L'}</div><div><strong>{source.company_name}</strong><span>{source.provider} · {source.board_token}</span></div><button className="icon-button" aria-label={`Remove ${source.company_name}`} onClick={() => void removeSource(source.id)}><Trash2 size={16} /></button></article>)}</div>}
            </section>
          </div>
        )}

        {activeTab === 'jobs' && (
          <div className="jobs-layout">
            <form className="search-bar" onSubmit={onSearchSubmit}><label><Search size={17} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Job title or skills" /></label><label><input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Location" /></label><button className="primary-button" disabled={busy || sources.length === 0}>{busy ? 'Searching...' : 'Search'}</button></form>
            {searchSummary && <p className="search-summary">{searchSummary}</p>}
            {sources.length === 0 ? <div className="empty-state large"><Building2 size={32} /><h2>Add a job board</h2><p>Configure Greenhouse or Lever before searching.</p><button className="secondary-button" onClick={() => setActiveTab('sources')}>Configure sources</button></div> : jobs.length === 0 ? <div className="empty-state large"><Search size={32} /><h2>No jobs loaded</h2><p>Search your configured boards to see matches.</p></div> : <div className="job-list">{jobs.map((job) => <article className="job-card" key={job.id}><div className="job-card-main"><div className="company-mark">{job.company_name.slice(0, 1).toUpperCase()}</div><div><p className="company-name">{job.company_name}</p><h2>{job.title}</h2><div className="job-meta">{job.location && <span>{job.location}</span>}<span>{job.employment_type || job.provider}</span></div></div></div>{job.description && <p className="job-description">{job.description}</p>}<a className="secondary-button" href={job.job_url} target="_blank" rel="noreferrer">View listing</a></article>)}</div>}
          </div>
        )}
      </section>
    </main>
  )
}

export default App
