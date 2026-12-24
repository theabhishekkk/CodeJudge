import { describe, expect, it } from 'vitest';
import { createBatchTemplate, createProblemCatalog } from './catalogDownloads';
import { parseBatchInput } from './batchUtils';
import { LANGUAGES } from './languages';

describe('problem and batch downloads', () => {
  it('creates a dynamic A+B batch example for every supported language', () => {
    const csv = createBatchTemplate(42);

    expect(csv).toContain('"problem_id","language_id","source_code","sample_id"');
    expect(csv).toContain('"42","python3"');
    expect(csv).toContain('"42","rust"');
    expect(LANGUAGES.every(({ id }) => csv.includes(`"example-${id}"`))).toBe(true);

    const parsed = parseBatchInput(csv, 'template.csv');
    expect(parsed.errors).toEqual([]);
    expect(parsed.items).toHaveLength(LANGUAGES.length);
    expect(parsed.items.every((item) => item.problem_id === 42)).toBe(true);
    expect(parsed.items.map((item) => item.language_id)).toEqual(LANGUAGES.map(({ id }) => id));
  });

  it('exports public problem details and protects spreadsheet formula cells', () => {
    const csv = createProblemCatalog([{
      id: 7,
      title: '=IMPORTXML("bad")',
      statement: 'Try "quoted" input, safely.',
      time_limit_ms: 1000,
      memory_limit_mb: 128,
      difficulty: 'easy',
      topic: 'Math',
      dataset: null,
      external_id: null,
      entry_point: null,
      progress: null,
    }]);

    expect(csv).toContain('"\'=IMPORTXML(""bad"")"');
    expect(csv).toContain('"Try ""quoted"" input, safely."');
    expect(csv).toContain(LANGUAGES.map(({ id }) => id).join(', '));
    expect(csv).toContain('"easy","Math"');
    expect(csv).not.toContain('hidden');
  });
});
