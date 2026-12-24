import { LANGUAGES, type LanguageId } from './languages';
import type { ProblemSummary } from './api';

const A_PLUS_B_SOLUTIONS: Record<LanguageId, string> = {
  python3: 'import sys\na, b = map(int, sys.stdin.read().split())\nprint(a + b)\n',
  cpp17: '#include <iostream>\nint main() { long long a, b; std::cin >> a >> b; std::cout << a + b << \'\\n\'; }\n',
  javascript: "const fs = require('fs');\nconst [a, b] = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\nconsole.log(a + b);\n",
  java: 'import java.util.*;\npublic class Main { public static void main(String[] args) { Scanner s = new Scanner(System.in); System.out.println(s.nextLong() + s.nextLong()); } }\n',
  go: 'package main\nimport "fmt"\nfunc main() { var a, b int64; fmt.Scan(&a, &b); fmt.Println(a + b) }\n',
  rust: 'use std::io::{self, Read};\nfn main() { let mut s = String::new(); io::stdin().read_to_string(&mut s).unwrap(); let mut it = s.split_whitespace(); let a: i64 = it.next().unwrap().parse().unwrap(); let b: i64 = it.next().unwrap().parse().unwrap(); println!("{}", a + b); }\n',
};

function csvCell(value: string | number): string {
  const text = String(value);
  const safeText = /^[\t\r ]*[=+\-@]/.test(text) ? `'${text}` : text;
  return `"${safeText.replace(/"/g, '""')}"`;
}

function toCsv(rows: Array<Array<string | number>>): string {
  return `${rows.map((row) => row.map(csvCell).join(',')).join('\n')}\n`;
}

export function createBatchTemplate(problemId: number): string {
  const rows: Array<Array<string | number>> = [
    ['problem_id', 'language_id', 'source_code', 'sample_id'],
    ...LANGUAGES.map(({ id }) => [
      problemId,
      id,
      A_PLUS_B_SOLUTIONS[id],
      `example-${id}`,
    ]),
  ];
  return toCsv(rows);
}

export function createProblemCatalog(problems: ProblemSummary[]): string {
  const languages = LANGUAGES.map(({ id }) => id).join(', ');
  const rows: Array<Array<string | number>> = [
    ['problem_id', 'title', 'difficulty', 'topic', 'time_limit_ms', 'memory_limit_mb', 'available_languages', 'statement'],
    ...problems.map((problem) => [
      problem.id,
      problem.title,
      problem.difficulty,
      problem.topic,
      problem.time_limit_ms,
      problem.memory_limit_mb,
      languages,
      problem.statement,
    ]),
  ];
  return toCsv(rows);
}
