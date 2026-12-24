import { describe, expect, it } from 'vitest';
import type { ProblemSummary } from './api';
import { filterProblems, parseStatement, progressByDifficulty } from './problemFilters';

function problem(id: number, overrides: Partial<ProblemSummary>): ProblemSummary {
  return {
    id, title: `Problem ${id}`, statement: '', time_limit_ms: 1000, memory_limit_mb: 128,
    difficulty: 'easy', topic: 'Math', progress: null,
    dataset: null, external_id: null, entry_point: null, ...overrides,
  };
}

const problems = [
  problem(1, { title: 'Two Sum', topic: 'Hashing', progress: 'solved' }),
  problem(2, { title: 'Edit Distance', topic: 'Dynamic Programming', difficulty: 'medium', progress: 'attempted' }),
  problem(3, { title: 'N-Queens Count', topic: 'Backtracking', difficulty: 'hard' }),
];
const none = { search: '', difficulty: '', topic: '', progress: '' };
const ids = (filters: Partial<typeof none>) => filterProblems(problems, { ...none, ...filters }).map(({ id }) => id);

describe('problem filters', () => {
  it('matches every search word in the title or topic', () => {
    expect(ids({})).toEqual([1, 2, 3]);
    expect(ids({ search: ' SUM two ' })).toEqual([1]);
    expect(ids({ search: 'dynamic edit' })).toEqual([2]);
    expect(ids({ search: 'two queens' })).toEqual([]);
  });

  it('combines difficulty, topic, and progress', () => {
    expect(ids({ difficulty: 'hard' })).toEqual([3]);
    expect(ids({ progress: 'new' })).toEqual([3]);
    expect(ids({ progress: 'solved', topic: 'Hashing' })).toEqual([1]);
    expect(ids({ progress: 'solved', difficulty: 'hard' })).toEqual([]);
  });

  it('counts solved problems per difficulty', () => {
    expect(progressByDifficulty(problems)).toEqual([
      { difficulty: 'easy', total: 1, solved: 1 },
      { difficulty: 'medium', total: 1, solved: 0 },
      { difficulty: 'hard', total: 1, solved: 0 },
    ]);
  });

  it('separates labelled sections from the description', () => {
    expect(parseStatement('Add them.\n\nInput: n and k.\nOutput: the sum.')).toEqual([
      { label: null, text: 'Add them.' },
      { label: 'Input', text: 'n and k.' },
      { label: 'Output', text: 'The sum.' },
    ]);
  });
});
