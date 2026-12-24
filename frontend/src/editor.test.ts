import { describe, expect, it } from 'vitest';
import { indentSelection } from './editor';

describe('indentSelection', () => {
  it('inserts an indent at the caret', () => {
    expect(indentSelection('ab', 1, 1)).toEqual({ value: 'a    b', start: 5, end: 5 });
  });

  it('indents every selected line and keeps the same text selected', () => {
    const result = indentSelection('one\ntwo\nthree', 5, 9);
    expect(result.value).toBe('one\n    two\n    three');
    expect(result.value.slice(result.start, result.end)).toBe('wo\n    t');
  });
});
