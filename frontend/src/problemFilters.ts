import type { Difficulty, ProblemSummary } from './api';

export const DIFFICULTIES: Difficulty[] = ['easy', 'medium', 'hard'];

export interface ProblemFilters {
  search: string;
  difficulty: string;
  topic: string;
  progress: string;
}

/** Problems that match every filter; an empty filter matches everything. */
export function filterProblems(problems: ProblemSummary[], filters: ProblemFilters): ProblemSummary[] {
  const words = filters.search.toLowerCase().split(/\s+/).filter(Boolean);
  return problems.filter((problem) => {
    const text = `${problem.id} ${problem.title} ${problem.topic}`.toLowerCase();
    return words.every((word) => text.includes(word))
      && (!filters.difficulty || problem.difficulty === filters.difficulty)
      && (!filters.topic || problem.topic === filters.topic)
      && (!filters.progress || (problem.progress ?? 'new') === filters.progress);
  });
}

export function progressByDifficulty(problems: ProblemSummary[]) {
  return DIFFICULTIES.map((difficulty) => {
    const group = problems.filter((problem) => problem.difficulty === difficulty);
    return { difficulty, total: group.length, solved: group.filter((problem) => problem.progress === 'solved').length };
  });
}

export interface StatementPart {
  label: string | null;
  text: string;
}

/** Start a section with a capital letter, but leave variable names such as "n" alone. */
function capitalize(text: string): string {
  return /^[a-z]{2}/.test(text) ? text[0].toUpperCase() + text.slice(1) : text;
}

/** Split a statement into its description and labelled sections such as "Input: …". */
export function parseStatement(statement: string): StatementPart[] {
  return statement.split('\n').filter((line) => line.trim()).map((line) => {
    const match = /^(Input|Output|Constraints): (.*)$/.exec(line);
    return match ? { label: match[1], text: capitalize(match[2]) } : { label: null, text: line };
  });
}
