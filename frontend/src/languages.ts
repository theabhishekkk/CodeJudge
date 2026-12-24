export const LANGUAGES = [
  {
    id: 'python3',
    label: 'Python 3',
    extension: '.py',
    starter: 'import sys\n\ndef solve():\n    data = sys.stdin.read().strip().split()\n    # TODO: implement your solution\n    print(data)\n\nif __name__ == "__main__":\n    solve()\n',
  },
  {
    id: 'cpp17',
    label: 'C++17',
    extension: '.cpp',
    starter: '#include <iostream>\nusing namespace std;\n\nint main() {\n    // Read input, solve the problem, and print the answer\n    return 0;\n}\n',
  },
  {
    id: 'javascript',
    label: 'JavaScript (Node.js 22)',
    extension: '.js',
    starter: "const fs = require('fs');\nconst input = fs.readFileSync(0, 'utf8').trim().split(/\\s+/);\n// TODO: implement your solution\nconsole.log(input.join(' '));\n",
  },
  {
    id: 'java',
    label: 'Java 21',
    extension: '.java',
    starter: 'import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner scanner = new Scanner(System.in);\n        // TODO: implement your solution\n    }\n}\n',
  },
  {
    id: 'go',
    label: 'Go 1.24',
    extension: '.go',
    starter: 'package main\n\nimport (\n    "fmt"\n)\n\nfunc main() {\n    // TODO: read input, solve the problem, and print the answer\n    fmt.Println()\n}\n',
  },
  {
    id: 'rust',
    label: 'Rust stable',
    extension: '.rs',
    starter: 'use std::io::{self, Read};\n\nfn main() {\n    let mut input = String::new();\n    io::stdin().read_to_string(&mut input).unwrap();\n    // TODO: implement your solution\n    print!("{}", input);\n}\n',
  },
] as const;

export type LanguageId = (typeof LANGUAGES)[number]['id'];

export function isLanguageId(value: unknown): value is LanguageId {
  return LANGUAGES.some((language) => language.id === value);
}

export function getLanguage(id: LanguageId) {
  const language = LANGUAGES.find((item) => item.id === id);
  if (!language) throw new Error(`Unknown language: ${id}`);
  return language;
}

export const LANGUAGE_FILE_ACCEPT = `${LANGUAGES.map((language) => language.extension).join(',')},.cc`;

export function languageLabel(id: string): string {
  return LANGUAGES.find((item) => item.id === id)?.label ?? id;
}
