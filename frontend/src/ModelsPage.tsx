import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, type ModelStats } from './api';

const VERDICT_ORDER = ['AC', 'WA', 'CE', 'RE', 'TLE', 'MLE'];

const DATASETS = [
  { id: '', label: 'All problems' },
  { id: 'humaneval', label: 'HumanEval' },
  { id: 'mbpp', label: 'MBPP (sanitized)' },
];

function percent(value: number | null) {
  return value == null ? '—' : `${value.toFixed(1)}%`;
}

export function ModelsPage() {
  const [models, setModels] = useState<ModelStats[] | null>(null);
  const [dataset, setDataset] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    let current = true;
    setModels(null);
    setError('');
    api.getModelStats(dataset)
      .then((rows) => { if (current) setModels(rows); })
      .catch((cause: unknown) => {
        if (current) setError(cause instanceof Error ? cause.message : 'Could not load models.');
      });
    return () => { current = false; };
  }, [dataset]);

  return (
    <>
      <div className="page-title"><p className="eyebrow">Benchmark</p><h1>Model comparison</h1></div>
      <p className="section-lead">
        Every graded submission that has a model name, ranked by pass rate. pass@k is the chance that at least one
        of k samples solves a problem, averaged over problems with at least k samples.
      </p>
      <div className="editor-toolbar">
        <select value={dataset} onChange={(event) => setDataset(event.target.value)} aria-label="Benchmark">
          {DATASETS.map((item) => <option value={item.id} key={item.id}>{item.label}</option>)}
        </select>
      </div>
      {error ? <div className="empty-state" role="alert">{error}</div> : models === null ? (
        <div className="loading" role="status">Loading models…</div>
      ) : models.length === 0 ? (
        <div className="empty-state">
          <p>No graded model runs here yet. Set a model name when you run a batch.</p>
          <Link className="button button-primary" to="/batch">Run a batch</Link>
        </div>
      ) : (
        <section className="card table-card">
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Model</th><th>Pass rate</th><th>pass@1</th><th>pass@5</th><th>pass@10</th>
                  <th>Samples</th><th>Problems</th><th>Median AC time</th><th>Verdicts</th>
                </tr>
              </thead>
              <tbody>
                {models.map((model) => (
                  <tr key={model.model_name}>
                    <td><strong>{model.model_name}</strong></td>
                    <td>{percent(model.pass_rate)}</td>
                    <td>{percent(model.pass_at['1'])}</td>
                    <td>{percent(model.pass_at['5'])}</td>
                    <td>{percent(model.pass_at['10'])}</td>
                    <td>{model.total}</td>
                    <td>{model.problems}</td>
                    <td>{model.median_accepted_ms == null ? '—' : `${model.median_accepted_ms} ms`}</td>
                    <td>
                      <div
                        className="batch-verdict-bar model-verdict-bar"
                        role="img"
                        aria-label={VERDICT_ORDER.map((verdict) => `${verdict} ${model.verdicts[verdict] ?? 0}`).join(', ')}
                      >
                        {VERDICT_ORDER.filter((verdict) => model.verdicts[verdict]).map((verdict) => (
                          <span
                            className={`bar-${verdict.toLowerCase()}`}
                            key={verdict}
                            title={`${verdict}: ${model.verdicts[verdict]}`}
                            style={{ width: `${(model.verdicts[verdict] / model.total) * 100}%` }}
                          />
                        ))}
                      </div>
                    </td>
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
