const test = require('node:test');
const assert = require('node:assert/strict');
const { seed } = require('../src/seed.ts');

test('seed deliberately fails', () => {
  assert.equal(seed(1), 3);
});
