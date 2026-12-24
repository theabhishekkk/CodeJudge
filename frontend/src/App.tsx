import { useEffect, useMemo, useState } from 'react';
import { flushSync } from 'react-dom';
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom';
import {
  ApiError,
  api,
  type Problem,
  type StatsSummary,
  type Submission,
  type SubmissionSummary,
} from './api';
import { BatchCreatePage, BatchHistoryPage, BatchLivePage } from './BatchPages';
import { useAuth } from './auth';
import { ModelsPage } from './ModelsPage';
import { indentSelection } from './editor';
import { useNotice } from './notice';
import { getLanguage, isLanguageId, LANGUAGES, type LanguageId } from './languages';

const VERDICT_GUIDE = [
  { code: 'AC', name: 'Accepted', description: 'Your solution passed every test case.', tone: 'success' },
  { code: 'WA', name: 'Wrong Answer', description: 'The program ran, but its output differed from the expected answer.', tone: 'danger' },
  { code: 'CE', name: 'Compile Error', description: 'The compiler rejected the source, so no test was run. The compiler message is shown with the result.', tone: 'danger' },
  { code: 'RE', name: 'Runtime Error', description: 'The program crashed or exited with an error.', tone: 'danger' },
  { code: 'TLE', name: 'Time Limit Exceeded', description: 'The solution used more CPU time than the problem allows, or waited far too long.', tone: 'warning' },
  { code: 'MLE', name: 'Memory Limit Exceeded', description: 'The solution exceeded the problem memory limit.', tone: 'warning' },
];

function PageTitle({ eyebrow, children }: { eyebrow?: string; children: string }) {
  return (
    <div className="page-title">
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1>{children}</h1>
    </div>
  );
}

function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status">{label}</div>;
}

function EmptyState({ children }: { children: string }) {
  return <div className="empty-state">{children}</div>;
}

function VerdictBadge({ verdict, status }: { verdict?: string | null; status?: string }) {
  const label = verdict ?? status ?? 'PENDING';
  const tone =
    label === 'AC' ? 'success'
      : ['WA', 'RE', 'CE', 'ERROR'].includes(label) ? 'danger'
        : label === 'TLE' || label === 'MLE' ? 'warning'
          : 'neutral';
  return <span className={`badge badge-${tone}`}>{label}</span>;
}

function AppLayout() {
  const { user, logout } = useAuth();
  const { notice, dismiss, showNotice } = useNotice();
  const navigate = useNavigate();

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
                <button className="profile-logout" onClick={logout} title="Sign out" aria-label="Sign out">↗</button>
              </div>
            </>
          ) : (
            <>
              <Link to="/login">Sign in</Link>
              <Link className="button button-primary button-small" to="/register">Create account</Link>
            </>
          )}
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
      <footer className="footer">CodeJudge <span>·</span> Research-grade code evaluation</footer>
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

function ProblemsPage() {
  const [problems, setProblems] = useState<Problem[] | null>(null);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<'default' | 'fastest' | 'memory'>('default');
  useEffect(() => {
    api.getProblems().then(setProblems).catch((cause: unknown) => setError(errorMessage(cause)));
  }, []);
  const visibleProblems = useMemo(() => {
    const query = search.trim().toLowerCase();
    const items = (problems ?? []).filter((problem) =>
      !query
      || problem.title.toLowerCase().includes(query)
      || problem.statement.toLowerCase().includes(query),
    );
    if (sort === 'fastest') return [...items].sort((a, b) => a.time_limit_ms - b.time_limit_ms);
    if (sort === 'memory') return [...items].sort((a, b) => a.memory_limit_mb - b.memory_limit_mb);
    return items;
  }, [problems, search, sort]);

  return (
    <>
      <div className="problem-page-heading">
        <div>
          <PageTitle eyebrow="Problem set">Choose a challenge</PageTitle>
          <p className="section-lead">Practice with curated algorithmic problems in isolated containers.</p>
        </div>
        <div className="problem-toolbar">
          <label className="search-control">
            <span aria-hidden="true">⌕</span>
            <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search problems" aria-label="Search problems" />
          </label>
          <select value={sort} onChange={(event) => setSort(event.target.value as 'default' | 'fastest' | 'memory')} aria-label="Sort problems">
            <option value="default">Problem order</option>
            <option value="fastest">Fastest limit</option>
            <option value="memory">Lowest memory</option>
          </select>
        </div>
      </div>
      {error ? <EmptyState>{error}</EmptyState> : problems === null ? <Loading label="Loading problems…" /> : visibleProblems.length === 0 ? <EmptyState>No problems match your search.</EmptyState> : (
        <div className="problem-grid">
          {visibleProblems.map((problem) => (
            <Link className="card problem-card" to={`/problem/${problem.id}`} key={problem.id}>
              <div className="problem-card-top">
                <span className="problem-index">#{problem.id}</span>
                <span className={`difficulty ${problem.time_limit_ms <= 1000 ? 'difficulty-easy' : 'difficulty-medium'}`}>
                  {problem.time_limit_ms <= 1000 ? 'Easy' : 'Medium'}
                </span>
              </div>
              <h2>{problem.title}</h2>
              <p>{problem.statement}</p>
              <div className="problem-meta">
                <span>{problem.time_limit_ms} ms</span>
                <span>{problem.memory_limit_mb} MB</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}

function ProblemPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { showNotice } = useNotice();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [searchParams] = useSearchParams();
  const [language, setLanguage] = useState<LanguageId>(() => {
    const requested = searchParams.get('language');
    return isLanguageId(requested) ? requested : 'python3';
  });
  const [source, setSource] = useState<string>(getLanguage(language).starter);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!id) return;
    setProblem(null);
    setError('');
    const saved = localStorage.getItem(`codejudge.draft.${id}.${language}`);
    setSource(saved ?? getLanguage(language).starter);
    api.getProblem(id)
      .then(setProblem)
      .catch((cause: unknown) => setError(errorMessage(cause)));
  }, [id]);

  function changeLanguage(next: LanguageId) {
    if (id) localStorage.setItem(`codejudge.draft.${id}.${language}`, source);
    setLanguage(next);
    const saved = id ? localStorage.getItem(`codejudge.draft.${id}.${next}`) : null;
    setSource(saved ?? getLanguage(next).starter);
  }

  async function submitSolution() {
    if (!id || !source.trim()) {
      setError('Add your solution before submitting.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      if (id) localStorage.setItem(`codejudge.draft.${id}.${language}`, source);
      const submission = await api.createSubmission({
        problem_id: Number(id),
        language_id: language,
        source_code: source,
      });
      showNotice('Submission queued. Results will update automatically.', 'success');
      navigate(`/submissions/${submission.id}`);
    } catch (cause) {
      const message = errorMessage(cause);
      setError(message);
      showNotice(message, 'error');
    } finally {
      setSubmitting(false);
    }
  }

  if (error && !problem) return <EmptyState>{error}</EmptyState>;
  if (!problem) return <Loading label="Loading problem…" />;

  return (
    <>
      <Link className="back-link" to="/problems">← All problems</Link>
      <div className="problem-layout">
        <section className="problem-description">
          <PageTitle eyebrow={`Problem #${problem.id}`}>{problem.title}</PageTitle>
          <div className="problem-limits">
            <span><strong>{problem.time_limit_ms} ms</strong> CPU time limit</span>
            <span><strong>{problem.memory_limit_mb} MB</strong> memory limit</span>
          </div>
          <article className="card statement-card">
            <h2>Problem statement</h2>
            <p className="statement-text">{problem.statement}</p>
            {problem.sample_tests.length > 0 && (
              <div className="sample-list">
                <h3>Sample tests</h3>
                {problem.sample_tests.map((sample) => (
                  <div className="sample-case" key={sample.ordinal}>
                    <span className="sample-label">Sample {sample.ordinal}</span>
                    <div className="sample-columns">
                      <div><span>Input</span><pre>{sample.input}</pre></div>
                      <div><span>Output</span><pre>{sample.expected_output}</pre></div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </article>
        </section>
        <section className="card editor-card" aria-label="Code editor">
          <div className="editor-toolbar">
            <label htmlFor="language" className="sr-only">Programming language</label>
            <select id="language" value={language} onChange={(event) => changeLanguage(event.target.value as LanguageId)}>
              {LANGUAGES.map((item) => <option value={item.id} key={item.id}>{item.label}</option>)}
            </select>
            <span className="editor-hint">Ctrl+Enter to submit · {source.split('\n').length} lines</span>
          </div>
          <div className="editor-body">
            <div className="line-numbers" aria-hidden="true">
              {source.split('\n').map((_, index) => <span key={index}>{index + 1}</span>)}
            </div>
            <label htmlFor="source-code" className="sr-only">Solution source code</label>
            <textarea
              id="source-code"
              className="code-editor"
              spellCheck={false}
              autoCapitalize="off"
              autoCorrect="off"
              value={source}
              onChange={(event) => {
                setSource(event.target.value);
                if (id) localStorage.setItem(`codejudge.draft.${id}.${language}`, event.target.value);
              }}
              onKeyDown={(event) => {
                if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
                  event.preventDefault();
                  if (!submitting) void submitSolution();
                } else if (event.key === 'Tab' && !event.shiftKey) {
                  event.preventDefault();
                  const editor = event.currentTarget;
                  const next = indentSelection(editor.value, editor.selectionStart, editor.selectionEnd);
                  // Commit before restoring the caret, or the next keystroke lands in the wrong place.
                  flushSync(() => setSource(next.value));
                  editor.setSelectionRange(next.start, next.end);
                }
              }}
              aria-label="Solution source code"
            />
          </div>
          <div className="editor-footer">
            {error && <p className="inline-error" role="alert">{error}</p>}
            <button className="button button-primary" onClick={submitSolution} disabled={submitting}>
              {submitting ? 'Submitting…' : '▶ Submit solution'}
            </button>
          </div>
        </section>
      </div>
      <AICoachPanel problemId={problem.id} language={language} source={source} />
    </>
  );
}

function AICoachPanel({
  problemId,
  language,
  source,
}: {
  problemId: number;
  language: LanguageId;
  source: string;
}) {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [model, setModel] = useState('');
  const [statusError, setStatusError] = useState('');
  const [mode, setMode] = useState<'hint' | 'explain' | 'review'>('hint');
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [requestError, setRequestError] = useState('');
  const [working, setWorking] = useState(false);

  useEffect(() => {
    let active = true;
    api.getAICoachStatus()
      .then((status) => {
        if (!active) return;
        setEnabled(status.enabled);
        setModel(status.model);
        setStatusError('');
      })
      .catch((cause: unknown) => {
        if (!active) return;
        setStatusError(errorMessage(cause));
      });
    return () => { active = false; };
  }, []);

  async function askCoach() {
    setWorking(true);
    setRequestError('');
    setAnswer('');
    try {
      const response = await api.askAICoach({
        problem_id: problemId,
        mode,
        language_id: language,
        source_code: source,
        question,
      });
      setAnswer(response.answer);
      setModel(response.model);
    } catch (cause) {
      setRequestError(errorMessage(cause));
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="card ai-coach">
      <div className="card-heading">
        <p className="eyebrow">Optional · local model</p>
        <h2>AI problem coach</h2>
        <p className="muted-copy">
          Uses {model || 'Ollama'} running on your own machine. Your question and current code go only to that
          configured local service; hidden tests and expected answers are never sent.
        </p>
      </div>
      {statusError ? (
        <p className="inline-error" role="alert">Could not check local AI status: {statusError}</p>
      ) : enabled === false ? (
        <p className="muted-copy">Disabled by default. See README for the optional local Ollama setup.</p>
      ) : (
        <div className="ai-coach-controls">
          <label className="field">
            <span>Coaching mode</span>
            <select value={mode} onChange={(event) => setMode(event.target.value as typeof mode)}>
              <option value="hint">Give me a hint</option>
              <option value="explain">Explain an approach</option>
              <option value="review">Review my code</option>
            </select>
          </label>
          <label className="field">
            <span>Question (optional)</span>
            <textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              maxLength={1500}
              placeholder="What part are you unsure about?"
            />
          </label>
          <button
            className="button button-quiet"
            onClick={() => void askCoach()}
            disabled={enabled !== true || working}
          >
            {working ? 'Thinking locally…' : 'Ask local coach'}
          </button>
        </div>
      )}
      {requestError && <p className="inline-error" role="alert">{requestError}</p>}
      {answer && <pre className="ai-coach-answer">{answer}</pre>}
    </section>
  );
}

function SubmissionPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [problemTitle, setProblemTitle] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!id) return undefined;
    let active = true;
    let timeout: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const next = await api.getSubmission(id);
        if (!active) return;
        setSubmission(next);
        setError('');
        if (next.status !== 'COMPLETED' && next.status !== 'ERROR' && next.status !== 'CANCELLED') {
          timeout = setTimeout(poll, 1000);
        }
      } catch (cause) {
        if (!active) return;
        setError(errorMessage(cause));
        timeout = setTimeout(poll, 1000);
      }
    };
    void poll();
    return () => {
      active = false;
      if (timeout) clearTimeout(timeout);
    };
  }, [id]);

  useEffect(() => {
    if (!submission?.problem_id) return;
    api.getProblem(String(submission.problem_id))
      .then((problem) => setProblemTitle(problem.title))
      .catch(() => undefined);
  }, [submission?.problem_id]);

  if (error && !submission) return <EmptyState>{error}</EmptyState>;
  if (!submission) return <Loading label="Loading submission…" />;
  const completed = ['COMPLETED', 'ERROR', 'CANCELLED'].includes(submission.status);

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
                    <td>{test.memory_kb} KB</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card source-card">
        <div className="table-heading">
          <div><p className="eyebrow">{submission.language_id}{submission.model_name ? ` · ${submission.model_name}` : ''}</p><h2>Submitted code</h2></div>
          <button className="button button-quiet" onClick={() => openInEditor(submission)}>Edit and resubmit</button>
        </div>
        <pre className="source-view">{submission.source_code}</pre>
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
                    <td><span className="language-pill">{item.language_id}</span></td>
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
    return Object.entries(stats.verdicts).map(([verdict, count]) => ({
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
                  <div><strong>{problemNames[item.problem_id] ?? `Problem #${item.problem_id}`}</strong><span>{item.language_id} · {formatDate(item.created_at)}</span></div>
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

function Metric({ label, value }: { label: string; value: string }) {
  return <div className="card metric-card"><span>{label}</span><strong>{value}</strong></div>;
}

function NotFound() {
  return <div className="card not-found"><p className="eyebrow">404</p><h1>Page not found</h1><Link className="button button-primary" to="/problems">Browse problems</Link></div>;
}

function formatMetric(value: number | null | undefined, unit: string) {
  return value == null ? '—' : `${value} ${unit}`;
}

function formatDate(value: string | null | undefined) {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.';
}

export default function App() {
  return <AppLayout />;
}
