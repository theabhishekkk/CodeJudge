import { useEffect, useMemo, useState } from 'react';
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useParams,
} from 'react-router-dom';
import {
  ApiError,
  api,
  type StatsSummary,
  type Submission,
  type SubmissionSummary,
} from './api';
import { BatchCreatePage, BatchHistoryPage, BatchLivePage } from './BatchPages';
import { useAuth } from './auth';
import { ModelsPage } from './ModelsPage';
import { CodeEditor } from './CodeEditor';
import { ProblemPage, ProblemsPage } from './ProblemPages';
import { currentTheme, setTheme } from './theme';
import { EmptyState, errorMessage, formatDate, formatMetric, Loading, Metric, PageTitle, VerdictBadge } from './ui';
import { isFinished, useSubmission } from './useSubmission';
import { useNotice } from './notice';
import { languageLabel } from './languages';

const VERDICT_GUIDE = [
  { code: 'AC', name: 'Accepted', description: 'Your solution passed every test case.', tone: 'success' },
  { code: 'WA', name: 'Wrong Answer', description: 'The program ran, but its output differed from the expected answer.', tone: 'danger' },
  { code: 'CE', name: 'Compile Error', description: 'The compiler rejected the source, so no test was run. The compiler message is shown with the result.', tone: 'danger' },
  { code: 'RE', name: 'Runtime Error', description: 'The program crashed or exited with an error.', tone: 'danger' },
  { code: 'TLE', name: 'Time Limit Exceeded', description: 'The solution used more CPU time than the problem allows, or waited far too long. JavaScript and Java get one extra second for start-up.', tone: 'warning' },
  { code: 'MLE', name: 'Memory Limit Exceeded', description: 'The solution exceeded the problem memory limit.', tone: 'warning' },
];

function AppLayout() {
  const { user, logout } = useAuth();
  const { notice, dismiss, showNotice } = useNotice();
  const navigate = useNavigate();
  const [theme, updateTheme] = useState(currentTheme);
  const nextTheme = theme === 'dark' ? 'light' : 'dark';

  function toggleTheme() {
    setTheme(nextTheme);
    updateTheme(nextTheme);
  }

  useEffect(() => {
    const handleUnauthorized = () => {
      logout();
      navigate('/login', { replace: true });
    };
    const handleApiNotice = (event: Event) => {
      const noticeEvent = event as CustomEvent<{ message: string; tone?: 'success' | 'error' | 'info' }>;
      showNotice(noticeEvent.detail.message, noticeEvent.detail.tone ?? 'error');
    };
    window.addEventListener('codejudge:unauthorized', handleUnauthorized);
    window.addEventListener('codejudge:notice', handleApiNotice);
    return () => {
      window.removeEventListener('codejudge:unauthorized', handleUnauthorized);
      window.removeEventListener('codejudge:notice', handleApiNotice);
    };
  }, [logout, navigate, showNotice]);

  return (
    <div className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/problems" aria-label="CodeJudge home">
          <span className="brand-mark">&lt;/&gt;</span>
          <span>Code<span className="brand-accent">Judge</span></span>
        </Link>
        <nav className="nav-links" aria-label="Main navigation">
          {user ? (
            <>
              <NavLink to="/problems" className={({ isActive }) => isActive ? 'nav-active' : ''}>Problems</NavLink>
              <NavLink to="/submissions" className={({ isActive }) => isActive ? 'nav-active' : ''}>Submissions</NavLink>
              <NavLink to="/dashboard" className={({ isActive }) => isActive ? 'nav-active' : ''}>Dashboard</NavLink>
              <NavLink to="/batch" className={({ isActive }) => isActive ? 'nav-active' : ''}>Batch Run</NavLink>
              <NavLink to="/batches" className={({ isActive }) => isActive ? 'nav-active' : ''}>Batches</NavLink>
              <NavLink to="/models" className={({ isActive }) => isActive ? 'nav-active' : ''}>Models</NavLink>
              <NavLink to="/verdict-guide" className={({ isActive }) => isActive ? 'nav-active' : ''}>Guide</NavLink>
              <div className="profile-menu">
                <span className="profile-avatar" aria-hidden="true">{user.email.charAt(0).toUpperCase()}</span>
                <span className="profile-info"><strong>My workspace</strong><small>{user.email}</small></span>
                <button className="profile-logout" onClick={logout}>Sign out</button>
              </div>
            </>
          ) : (
            <>
              <Link to="/login">Sign in</Link>
              <Link className="button button-primary button-small" to="/register">Create account</Link>
            </>
          )}
          <button className="icon-button" onClick={toggleTheme} title={`Use ${nextTheme} theme`} aria-label={`Use ${nextTheme} theme`}>
            {theme === 'dark' ? '☀' : '☾'}
          </button>
        </nav>
      </header>
      {notice && (
        <div className={`notice notice-${notice.tone}`} role="alert">
          <span>{notice.message}</span>
          <button className="notice-close" aria-label="Dismiss notification" onClick={dismiss}>×</button>
        </div>
      )}
      <main className="main-content">
        <Routes>
          <Route path="/" element={<Navigate to={user ? '/problems' : '/login'} replace />} />
          <Route path="/login" element={user ? <Navigate to="/problems" replace /> : <AuthPage mode="login" />} />
          <Route path="/register" element={user ? <Navigate to="/problems" replace /> : <AuthPage mode="register" />} />
          <Route path="/problems" element={<RequireAuth><ProblemsPage /></RequireAuth>} />
          <Route path="/problem/:id" element={<RequireAuth><ProblemPage /></RequireAuth>} />
          <Route path="/submissions" element={<RequireAuth><SubmissionsPage /></RequireAuth>} />
          <Route path="/submissions/:id" element={<RequireAuth><SubmissionPage /></RequireAuth>} />
          <Route path="/dashboard" element={<RequireAuth><DashboardPage /></RequireAuth>} />
          <Route path="/verdict-guide" element={<RequireAuth><VerdictGuidePage /></RequireAuth>} />
          <Route path="/models" element={<RequireAuth><ModelsPage /></RequireAuth>} />
          <Route path="/batch" element={<RequireAuth><BatchCreatePage /></RequireAuth>} />
          <Route path="/batches" element={<RequireAuth><BatchHistoryPage /></RequireAuth>} />
          <Route path="/batch/:id" element={<RequireAuth><BatchLivePage /></RequireAuth>} />
          <Route path="/stats" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <footer className="footer">CodeJudge <span>·</span> Isolated grading for generated code</footer>
    </div>
  );
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  return user ? <>{children}</> : <Navigate to="/login" replace />;
}

function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const isRegister = mode === 'register';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const { login } = useAuth();
  const { showNotice } = useNotice();
  const navigate = useNavigate();

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const response = isRegister
        ? await api.register(email, password)
        : await api.login(email, password);
      login(response.access_token, email);
      showNotice(isRegister ? 'Account created. You are signed in.' : 'Welcome back.', 'success');
      navigate('/problems', { replace: true });
    } catch (cause) {
      const message = cause instanceof ApiError
        ? cause.message
        : 'Unable to reach CodeJudge. Check your connection and try again.';
      setError(message);
      showNotice(message, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="auth-layout">
      <div className="auth-intro">
        <p className="eyebrow">A reliable benchmark for generated code</p>
        <h1>Write code.<br /><span>Prove it works.</span></h1>
        <p className="muted-copy">Submit solutions against isolated test cases and inspect reproducible verdicts, runtimes, and memory use.</p>
        <div className="auth-points">
          <span><i /> Fresh sandbox for each test</span>
          <span><i /> Hidden tests stay private</span>
          <span><i /> Python, C++, JavaScript, Java, Go, and Rust</span>
        </div>
      </div>
      <div className="card auth-card">
        <div className="card-heading">
          <p className="eyebrow">{isRegister ? 'Get started' : 'Welcome back'}</p>
          <h2>{isRegister ? 'Create your account' : 'Sign in to CodeJudge'}</h2>
          <p className="muted-copy">{isRegister ? 'Your account is ready in a few seconds.' : 'Continue evaluating solutions and benchmarks.'}</p>
        </div>
        <form className="form-stack" onSubmit={handleSubmit}>
          <label className="field">
            <span>Email</span>
            <input
              autoComplete="email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              required
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              autoComplete={isRegister ? 'new-password' : 'current-password'}
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={isRegister ? 'At least 6 characters' : 'Your password'}
              minLength={6}
              required
            />
          </label>
          {error && <p className="inline-error" role="alert">{error}</p>}
          <button className="button button-primary button-full" type="submit" disabled={submitting}>
            {submitting ? 'Please wait…' : isRegister ? 'Create account' : 'Sign in'}
          </button>
        </form>
        <p className="auth-switch">
          {isRegister ? 'Already have an account?' : 'New to CodeJudge?'}{' '}
          <Link to={isRegister ? '/login' : '/register'}>{isRegister ? 'Sign in' : 'Create an account'}</Link>
        </p>
      </div>
    </section>
  );
}

function SubmissionPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { submission, error } = useSubmission(id);
  const [problemTitle, setProblemTitle] = useState('');

  useEffect(() => {
    if (!submission?.problem_id) return;
    api.getProblem(String(submission.problem_id))
      .then((problem) => setProblemTitle(problem.title))
      .catch(() => undefined);
  }, [submission?.problem_id]);

  if (error && !submission) return <EmptyState>{error}</EmptyState>;
  if (!submission) return <Loading label="Loading submission…" />;
  const completed = isFinished(submission);

  return (
    <>
      <Link className="back-link" to="/submissions">← My submissions</Link>
      <div className="detail-heading">
        <div>
          <p className="eyebrow">Submission result</p>
          <h1>{problemTitle || `Problem #${submission.problem_id}`}</h1>
          <p className="muted-copy mono-text">{submission.id}</p>
        </div>
        <VerdictBadge verdict={submission.verdict} status={submission.status} />
      </div>
      {error && <div className="notice notice-error" role="status">{error} Retrying…</div>}
      {!completed && <div className="progress-banner"><span className="spinner" /> Your solution is running in a sandbox. This page refreshes automatically.</div>}
      {submission.detail && <pre className={`submission-detail ${submission.status === 'ERROR' || submission.verdict === 'CE' || submission.verdict === 'RE' ? 'submission-detail-error' : ''}`}>{submission.detail}</pre>}
      <div className="metric-grid">
        <Metric label="Wall time" value={formatMetric(submission.max_time_ms, 'ms')} />
        <Metric label="CPU time" value={formatMetric(submission.max_cpu_ms, 'ms')} />
        <Metric label="Peak memory" value={formatMetric(submission.max_memory_kb, 'KB')} />
        <Metric label="Submitted" value={formatDate(submission.created_at)} />
      </div>
      <section className="card table-card">
        <div className="table-heading"><div><p className="eyebrow">Execution</p><h2>Test case results</h2></div><span className="muted-copy">{submission.test_results.length} completed</span></div>
        {submission.test_results.length === 0 ? <EmptyState>{completed ? 'No tests were run for this submission.' : 'Test results will appear here as the worker runs each test.'}</EmptyState> : (
          <div className="table-scroll">
            <table>
              <thead><tr><th>Test</th><th>Status</th><th>Wall time</th><th>CPU time</th><th>Memory</th></tr></thead>
              <tbody>
                {submission.test_results.map((test) => (
                  <tr key={test.ordinal}>
                    <td>Case {test.ordinal}</td>
                    <td><VerdictBadge verdict={test.verdict} /></td>
                    <td>{test.wall_ms} ms</td>
                    <td>{test.cpu_ms} ms</td>
                    <td>{formatMetric(test.memory_kb, 'KB')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card source-card">
        <div className="table-heading">
          <div><p className="eyebrow">{languageLabel(submission.language_id)}{submission.model_name ? ` · ${submission.model_name}` : ''}</p><h2>Submitted code</h2></div>
          <button className="button button-quiet" onClick={() => openInEditor(submission)}>Edit and resubmit</button>
        </div>
        <CodeEditor value={submission.source_code} language={submission.language_id} label="Submitted code" readOnly />
      </section>
    </>
  );

  function openInEditor(current: Submission) {
    localStorage.setItem(`codejudge.draft.${current.problem_id}.${current.language_id}`, current.source_code);
    navigate(`/problem/${current.problem_id}?language=${encodeURIComponent(current.language_id)}`);
  }
}

function SubmissionsPage() {
  const [submissions, setSubmissions] = useState<SubmissionSummary[] | null>(null);
  const [problemNames, setProblemNames] = useState<Record<number, string>>({});
  const [error, setError] = useState('');

  useEffect(() => {
    api.getSubmissions().then(setSubmissions).catch((cause: unknown) => setError(errorMessage(cause)));
    api.getProblems().then((items) => {
      setProblemNames(Object.fromEntries(items.map((item) => [item.id, item.title])));
    }).catch(() => undefined);
  }, []);

  return (
    <>
      <PageTitle eyebrow="Your activity">My submissions</PageTitle>
      <p className="section-lead">Review verdicts and performance for your recent attempts.</p>
      {error ? <EmptyState>{error}</EmptyState> : submissions === null ? <Loading label="Loading submissions…" /> : submissions.length === 0 ? <EmptyState>No submissions yet. Pick a problem and submit your first solution.</EmptyState> : (
        <section className="card table-card">
          <div className="table-scroll">
            <table>
              <thead><tr><th>ID</th><th>Problem</th><th>Language</th><th>Verdict</th><th>Time</th><th>Memory</th><th>Submitted at</th></tr></thead>
              <tbody>
                {submissions.map((item) => (
                  <tr key={item.id}>
                    <td><Link className="mono-link" to={`/submissions/${item.id}`}>{item.id.slice(0, 8)}</Link></td>
                    <td><Link className="table-link" to={`/problem/${item.problem_id}`}>{problemNames[item.problem_id] ?? `Problem #${item.problem_id}`}</Link></td>
                    <td><span className="language-pill">{languageLabel(item.language_id)}</span></td>
                    <td><VerdictBadge verdict={item.verdict} status={item.status} /></td>
                    <td>{formatMetric(item.max_time_ms, 'ms')}</td>
                    <td>{formatMetric(item.max_memory_kb, 'KB')}</td>
                    <td>{formatDate(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function VerdictGuidePage() {
  return (
    <>
      <PageTitle eyebrow="Reference">Verdict guide</PageTitle>
      <p className="section-lead">Understand exactly what each submission outcome means.</p>
      <div className="verdict-guide-grid">
        {VERDICT_GUIDE.map((verdict) => (
          <article className="card verdict-guide-card" key={verdict.code}>
            <div className="verdict-guide-heading">
              <span className={`verdict-guide-symbol verdict-${verdict.tone}`}>{verdict.code}</span>
              <div><p className="eyebrow">{verdict.code}</p><h2>{verdict.name}</h2></div>
            </div>
            <p>{verdict.description}</p>
          </article>
        ))}
      </div>
    </>
  );
}

function DashboardPage() {
  const [stats, setStats] = useState<StatsSummary | null>(null);
  const [submissions, setSubmissions] = useState<SubmissionSummary[] | null>(null);
  const [problemNames, setProblemNames] = useState<Record<number, string>>({});
  const [error, setError] = useState('');
  useEffect(() => {
    api.getStats().then(setStats).catch((cause: unknown) => setError(errorMessage(cause)));
    api.getSubmissions()
      .then(setSubmissions)
      .catch((cause: unknown) => setError(errorMessage(cause)));
    api.getProblems()
      .then((items) => {
        setProblemNames(Object.fromEntries(items.map((item) => [item.id, item.title])));
      })
      .catch(() => undefined);
  }, []);
  const distribution = useMemo(() => {
    if (!stats) return [];
    const total = Object.values(stats.verdicts).reduce((sum, count) => sum + count, 0);
    return Object.entries(stats.verdicts).filter(([, count]) => count > 0).map(([verdict, count]) => ({
      verdict,
      count,
      percent: total > 0 ? (count / total) * 100 : 0,
    }));
  }, [stats]);

  if (error) return <EmptyState>{error}</EmptyState>;
  if (!stats) return <Loading label="Loading dashboard…" />;
  return (
    <>
      <div className="dashboard-heading">
        <div><PageTitle eyebrow="Command center">Your progress</PageTitle><p className="section-lead">Track your judging activity, verdicts, and performance.</p></div>
        <Link className="button button-primary" to="/problems">Solve a problem</Link>
      </div>
      <div className="dashboard-hero-grid">
        <article className="card pass-rate-card">
          <p className="eyebrow">Overall pass rate</p>
          <strong>{stats.pass_rate.toFixed(1)}<small>%</small></strong>
          <div className="pass-rate-ring" style={{ '--pass-rate': `${stats.pass_rate * 3.6}deg` } as React.CSSProperties}>
            <span>{stats.completed}/{stats.total}</span>
          </div>
        </article>
        <div className="dashboard-kpis">
          <Metric label="Submissions" value={String(stats.total)} />
          <Metric label="Accepted" value={String(stats.verdicts.AC ?? 0)} />
          <Metric label="Median runtime" value={formatMetric(stats.median_time_ms, 'ms')} />
          <Metric label="P95 memory" value={formatMetric(stats.p95_memory_kb, 'KB')} />
        </div>
      </div>
      <div className="dashboard-content-grid">
        <section className="card distribution-card">
          <div className="table-heading"><div><p className="eyebrow">Verdicts</p><h2>Verdict distribution</h2></div><Link className="text-button" to="/verdict-guide">View guide</Link></div>
          <div className="distribution-list">
            {distribution.map(({ verdict, count, percent }) => (
              <div className="distribution-row" key={verdict}>
                <div className="distribution-label"><VerdictBadge verdict={verdict} /><span>{count} {count === 1 ? 'submission' : 'submissions'}</span><strong>{percent.toFixed(1)}%</strong></div>
                <div className="bar-track"><span className={`bar-fill bar-${verdict.toLowerCase()}`} style={{ width: `${percent}%` }} /></div>
              </div>
            ))}
            {distribution.length === 0 && <EmptyState>No verdicts submitted yet.</EmptyState>}
          </div>
        </section>
        <section className="card recent-card">
          <div className="table-heading"><div><p className="eyebrow">Recent</p><h2>Latest submissions</h2></div><Link className="text-button" to="/submissions">View all</Link></div>
          {submissions && submissions.length > 0 ? (
            <div className="recent-list">
              {submissions.slice(0, 5).map((item) => (
                <Link className="recent-row" to={`/submissions/${item.id}`} key={item.id}>
                  <div><strong>{problemNames[item.problem_id] ?? `Problem #${item.problem_id}`}</strong><span>{languageLabel(item.language_id)} · {formatDate(item.created_at)}</span></div>
                  <VerdictBadge verdict={item.verdict} status={item.status} />
                </Link>
              ))}
            </div>
          ) : <EmptyState>Submit a solution to start your activity.</EmptyState>}
        </section>
      </div>
    </>
  );
}

function NotFound() {
  return <div className="card not-found"><p className="eyebrow">404</p><h1>Page not found</h1><Link className="button button-primary" to="/problems">Browse problems</Link></div>;
}

export default function App() {
  return <AppLayout />;
}
