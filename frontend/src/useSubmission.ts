import { useEffect, useState } from 'react';
import { api, type Submission } from './api';
import { errorMessage } from './ui';

export function isFinished(submission: Submission): boolean {
  return ['COMPLETED', 'ERROR', 'CANCELLED'].includes(submission.status);
}

/** Load a submission and refresh it every second until grading ends. */
export function useSubmission(id: string | null | undefined) {
  const [submission, setSubmission] = useState<Submission | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setSubmission(null);
    setError('');
    if (!id) return undefined;
    let active = true;
    let timeout: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      let finished = false;
      try {
        const next = await api.getSubmission(id);
        if (!active) return;
        setSubmission(next);
        setError('');
        finished = isFinished(next);
      } catch (cause) {
        if (!active) return;
        setError(errorMessage(cause));
      }
      if (!finished) timeout = setTimeout(poll, 1000);
    };
    void poll();
    return () => {
      active = false;
      if (timeout) clearTimeout(timeout);
    };
  }, [id]);

  return { submission, error };
}
