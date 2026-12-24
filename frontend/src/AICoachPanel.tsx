import { useEffect, useState } from 'react';
import { api } from './api';
import type { LanguageId } from './languages';
import { errorMessage } from './ui';

export function AICoachPanel({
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
