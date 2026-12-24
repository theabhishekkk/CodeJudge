import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { AICoachPanel } from './AICoachPanel';
import { api, type Difficulty, type Problem, type ProblemSummary } from './api';
import { CodeEditor } from './CodeEditor';
import { getLanguage, isLanguageId, LANGUAGES, type LanguageId } from './languages';
import { useNotice } from './notice';
import { DIFFICULTIES, filterProblems, parseStatement, progressByDifficulty } from './problemFilters';
import { EmptyState, errorMessage, formatMetric, Loading, PageTitle, VerdictBadge } from './ui';
import { isFinished, useSubmission } from './useSubmission';

const PROGRESS_LABEL = { solved: 'Solved', attempted: 'Attempted' };
const VERDICT_MESSAGE: Record<string, string> = {
  AC: 'Accepted. Every test passed.',
  WA: 'The output of a test was wrong.',
  CE: 'The code did not compile.',
  RE: 'The program crashed or exited with an error.',
  TLE: 'The program was too slow.',
  MLE: 'The program used too much memory.',
};

function DifficultyPill({ difficulty }: { difficulty: Difficulty }) {
  return <span className={`difficulty difficulty-${difficulty}`}>{difficulty}</span>;
}

function ProgressMark({ progress }: { progress: ProblemSummary['progress'] }) {
  const label = progress ? PROGRESS_LABEL[progress] : 'Not attempted';
  return (
    <span className={`progress-mark progress-${progress ?? 'new'}`} role="img" aria-label={label} title={label}>
      {progress === 'solved' ? '✓' : progress === 'attempted' ? '•' : ''}
    </span>
  );
}

export function ProblemsPage() {
  const navigate = useNavigate();
  const [problems, setProblems] = useState<ProblemSummary[] | null>(null);
  const [error, setError] = useState('');
  // Filters live in the URL, so going back from a problem restores them.
  const [params, setParams] = useSearchParams();
  const filters = {
    search: params.get('q') ?? '',
    difficulty: params.get('difficulty') ?? '',
    topic: params.get('topic') ?? '',
    progress: params.get('progress') ?? '',
  };

  useEffect(() => {
    api.getProblems().then(setProblems).catch((cause: unknown) => setError(errorMessage(cause)));
  }, []);

  const topics = useMemo(() => [...new Set((problems ?? []).map((problem) => problem.topic))].sort(), [problems]);

  function setFilter(name: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(name, value);
      else next.delete(name);
      return next;
    }, { replace: true });
  }

  if (error) return <EmptyState>{error}</EmptyState>;
  if (!problems) return <Loading label="Loading problems…" />;

  const visible = filterProblems(problems, filters);
  const unsolved = visible.filter((problem) => problem.progress !== 'solved');
  const solved = problems.filter((problem) => problem.progress === 'solved').length;

  return (
    <>
      <div className="problems-hero">
        <div>
          <PageTitle eyebrow="Problem set">Choose a challenge</PageTitle>
          <p className="section-lead">{problems.length} problems across {topics.length} topics, in six languages.</p>
        </div>
        <section className="card progress-card" aria-label="Your progress">
          <div className="progress-total"><strong>{solved}</strong><span>of {problems.length} solved</span></div>
          <div className="progress-bars">
            {progressByDifficulty(problems).map((group) => (
              <div key={group.difficulty}>
                <span>{group.difficulty}</span>
                <div className="bar-track">
                  <span className={`bar-fill fill-${group.difficulty}`} style={{ width: `${group.total ? (group.solved / group.total) * 100 : 0}%` }} />
                </div>
                <span>{group.solved}/{group.total}</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      <div className="problem-toolbar">
        <label className="search-control">
          <span aria-hidden="true">⌕</span>
          <input type="search" value={filters.search} onChange={(event) => setFilter('q', event.target.value)} placeholder="Search by title or topic" aria-label="Search problems" />
        </label>
        <div className="segmented" role="group" aria-label="Difficulty">
          {['', ...DIFFICULTIES].map((difficulty) => (
            <button key={difficulty} aria-pressed={filters.difficulty === difficulty} onClick={() => setFilter('difficulty', difficulty)}>
              {difficulty || 'All'}
            </button>
          ))}
        </div>
        <select value={filters.topic} onChange={(event) => setFilter('topic', event.target.value)} aria-label="Topic">
          <option value="">All topics</option>
          {topics.map((topic) => <option key={topic}>{topic}</option>)}
        </select>
        <select value={filters.progress} onChange={(event) => setFilter('progress', event.target.value)} aria-label="Progress">
          <option value="">Any progress</option>
          <option value="new">Not attempted</option>
          <option value="attempted">Attempted</option>
          <option value="solved">Solved</option>
        </select>
        <button
          className="button button-quiet"
          disabled={unsolved.length === 0}
          onClick={() => navigate(`/problem/${unsolved[Math.floor(Math.random() * unsolved.length)].id}`)}
        >
          Pick one for me
        </button>
      </div>

      {visible.length === 0 ? (
        <div className="card empty-state">
          <p>No problems match these filters.</p>
          <button className="button button-quiet" onClick={() => setParams({}, { replace: true })}>Clear filters</button>
        </div>
      ) : (
        <section className="card problem-list" aria-label="Problems">
          <p className="problem-count" role="status">{visible.length} {visible.length === 1 ? 'problem' : 'problems'}</p>
          {visible.map((problem) => (
            <Link className="problem-row" to={`/problem/${problem.id}`} key={problem.id}>
              <ProgressMark progress={problem.progress} />
              <span className="problem-index">{problem.id}</span>
              <strong>{problem.title}</strong>
              <span className="problem-topic">{problem.topic}</span>
              <span className="problem-limit">{problem.time_limit_ms / 1000} s · {problem.memory_limit_mb} MB</span>
              <DifficultyPill difficulty={problem.difficulty} />
            </Link>
          ))}
        </section>
      )}
    </>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const { showNotice } = useNotice();
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      showNotice('Your browser blocked access to the clipboard.', 'error');
    }
  }

  return <button className="text-button" onClick={() => void copy()} aria-label={`Copy ${label}`}>{copied ? 'Copied' : 'Copy'}</button>;
}

function ResultPanel({ submissionId, onAccepted }: { submissionId: string; onAccepted: () => void }) {
  const { submission, error } = useSubmission(submissionId);
  const verdict = submission?.verdict;
  const panel = useRef<HTMLElement>(null);
  const finished = submission !== null && isFinished(submission);

  useEffect(() => {
    if (verdict === 'AC') onAccepted();
  }, [verdict]);

  // Keep the result visible when the editor fills the screen.
  useEffect(() => {
    panel.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [submissionId, finished]);

  const tests = submission?.test_results ?? [];
  return (
    <section className="result-panel" ref={panel} aria-label="Submission result" aria-live="polite">
      <div className="result-heading">
        {finished ? <VerdictBadge verdict={submission.verdict} status={submission.status} /> : <span className="spinner" />}
        <strong>
          {!finished ? (submission?.status === 'RUNNING' ? 'Running your tests…' : 'Waiting for a worker…')
            : VERDICT_MESSAGE[submission.verdict ?? ''] ?? 'Grading stopped before a verdict.'}
        </strong>
        <Link className="text-button" to={`/submissions/${submissionId}`}>Full result</Link>
      </div>
      {error && <p className="inline-error" role="alert">{error} Retrying…</p>}
      {tests.length > 0 && (
        <div className="test-chips">
          {tests.map((test) => (
            <span className={`test-chip ${test.verdict === 'AC' ? 'test-chip-pass' : 'test-chip-fail'}`} key={test.ordinal} title={`${test.cpu_ms} ms CPU, ${test.memory_kb} KB`}>
              Test {test.ordinal} {test.verdict === 'AC' ? '✓' : test.verdict}
            </span>
          ))}
        </div>
      )}
      {finished && tests.length > 0 && (
        <p className="muted-copy">CPU time {formatMetric(submission.max_cpu_ms, 'ms')} · Memory {formatMetric(submission.max_memory_kb, 'KB')}</p>
      )}
      {submission?.detail && <pre className="submission-detail">{submission.detail}</pre>}
    </section>
  );
}

function ProblemLink({ problem, children }: { problem?: ProblemSummary; children: string }) {
  if (!problem) return <span className="button button-quiet button-small button-disabled" aria-hidden="true">{children}</span>;
  return <Link className="button button-quiet button-small" to={`/problem/${problem.id}`} title={problem.title}>{children}</Link>;
}

export function ProblemPage() {
  const { id = '' } = useParams();
  // A new key per problem resets the editor, the result, and the coach.
  return <Workspace id={id} key={id} />;
}

/** HumanEval statements are Python source; MBPP statements are prose. */
function functionStarter(problem: Problem) {
  return problem.dataset === 'humaneval' ? problem.statement : `def ${problem.entry_point}():\n    pass\n`;
}

function Workspace({ id }: { id: string }) {
  const { showNotice } = useNotice();
  const [searchParams] = useSearchParams();
  const [problem, setProblem] = useState<Problem | null>(null);
  const [problems, setProblems] = useState<ProblemSummary[]>([]);
  const [language, setLanguage] = useState<LanguageId>(() => {
    const requested = searchParams.get('language') ?? localStorage.getItem('codejudge.language');
    return isLanguageId(requested) ? requested : 'python3';
  });
  const [source, setSource] = useState<string>(() => loadDraft(language));
  const [submissionId, setSubmissionId] = useState<string | null>(null);
  const [solved, setSolved] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api.getProblem(id).then((loaded) => {
      if (loaded.entry_point) {
        // Benchmark tasks are Python only and start from the function's signature.
        const saved = localStorage.getItem(`codejudge.draft.${id}.python3`);
        setLanguage('python3');
        setSource(saved ?? functionStarter(loaded));
      }
      setProblem(loaded);
    }).catch((cause: unknown) => setError(errorMessage(cause)));
    api.getProblems().then(setProblems).catch(() => undefined);
  }, [id]);

  function draftKey(languageId: LanguageId) {
    return `codejudge.draft.${id}.${languageId}`;
  }

  function loadDraft(languageId: LanguageId): string {
    return localStorage.getItem(draftKey(languageId)) ?? getLanguage(languageId).starter;
  }

  function changeSource(next: string) {
    setSource(next);
    if (next === getLanguage(language).starter) localStorage.removeItem(draftKey(language));
    else localStorage.setItem(draftKey(language), next);
  }

  function changeLanguage(next: LanguageId) {
    localStorage.setItem('codejudge.language', next);
    setLanguage(next);
    setSource(loadDraft(next));
  }

  function resetSource() {
    const starter = problem?.entry_point ? functionStarter(problem) : getLanguage(language).starter;
    if (window.confirm('Replace your code with the starter code?')) changeSource(starter);
  }

  async function submitSolution() {
    if (submitting) return;
    if (!source.trim()) {
      setError('Add your solution before submitting.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const submission = await api.createSubmission({ problem_id: Number(id), language_id: language, source_code: source });
      setSubmissionId(submission.id);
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

  const index = problems.findIndex((item) => item.id === problem.id);
  const progress = solved ? 'solved' : problems[index]?.progress ?? null;

  return (
    <div className="workspace">
      <div className="workspace-bar">
        <Link className="back-link" to="/problems">← All problems</Link>
        <div className="workspace-nav">
          <ProblemLink problem={problems[index - 1]}>← Previous</ProblemLink>
          <ProblemLink problem={index < 0 ? undefined : problems[index + 1]}>Next →</ProblemLink>
        </div>
      </div>
      <div className="problem-layout">
        <section className="card problem-description">
          <PageTitle eyebrow={`Problem ${problem.id}`}>{problem.title}</PageTitle>
          <div className="problem-tags">
            <DifficultyPill difficulty={problem.difficulty} />
            <span className="tag">{problem.topic}</span>
            <span className="tag">{problem.time_limit_ms} ms CPU</span>
            <span className="tag">{problem.memory_limit_mb} MB</span>
            {progress && <span className={`tag tag-${progress}`}>{PROGRESS_LABEL[progress]}</span>}
          </div>
          <div className="statement">
            {parseStatement(problem.statement).map((part, position) => part.label
              ? <div className="statement-section" key={position}><h2>{part.label}</h2><p>{part.text}</p></div>
              : <p key={position}>{part.text}</p>)}
          </div>
          {problem.sample_tests.map((sample) => (
            <div className="sample-case" key={sample.ordinal}>
              <h2>Example {sample.ordinal}</h2>
              <div className="sample-columns">
                <div><div className="sample-heading"><span>Input</span><CopyButton text={sample.input} label={`input of example ${sample.ordinal}`} /></div><pre>{sample.input}</pre></div>
                <div><div className="sample-heading"><span>Output</span><CopyButton text={sample.expected_output} label={`output of example ${sample.ordinal}`} /></div><pre>{sample.expected_output}</pre></div>
              </div>
            </div>
          ))}
        </section>
        <section className="card editor-card" aria-label="Code editor">
          <div className="editor-toolbar">
            <select value={language} onChange={(event) => changeLanguage(event.target.value as LanguageId)} aria-label="Programming language">
              {LANGUAGES.filter((item) => !problem.entry_point || item.id === 'python3').map((item) => <option value={item.id} key={item.id}>{item.label}</option>)}
            </select>
            <button className="text-button" onClick={resetSource}>Reset code</button>
          </div>
          <CodeEditor value={source} language={language} label="Solution source code" onChange={changeSource} onSubmit={() => void submitSolution()} />
          <div className="editor-footer">
            {error ? <p className="inline-error" role="alert">{error}</p> : <span className="editor-hint">{problem.entry_point ? `Define ${problem.entry_point}(); the tests call it` : 'Read from standard input, print to standard output'}</span>}
            <button className="button button-primary" onClick={() => void submitSolution()} disabled={submitting} title="Ctrl+Enter">
              {submitting ? 'Submitting…' : 'Submit solution'}
            </button>
          </div>
          {submissionId && <ResultPanel submissionId={submissionId} onAccepted={() => setSolved(true)} />}
        </section>
      </div>
      <AICoachPanel problemId={problem.id} language={language} source={source} />
    </div>
  );
}
