const { test } = require('node:test');
const assert = require('node:assert/strict');
const { countWords } = require('../src/feature.ts');

test('empty string gives an empty map', () => {
  assert.deepEqual(countWords(''), new Map(), 'empty strings give empty maps');
});
test('repeats are counted', () => {
  assert.deepEqual(countWords('a a a'), new Map([['a', 3]]), 'repeated words are counted');
});
test('case-insensitive', () => {
  assert.deepEqual(countWords('The the THE'), new Map([['the', 3]]), 'word counts ignore case');
});
test('punctuation is stripped', () => {
  assert.deepEqual(countWords('hello, world! hello.'), new Map([['hello', 2], ['world', 1]]),
    'punctuation is stripped from word boundaries');
});
test('punctuation alone is skipped', () => {
  assert.deepEqual(countWords('...'), new Map(), 'punctuation alone is skipped');
});
