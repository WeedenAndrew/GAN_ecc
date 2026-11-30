const test = require('node:test');
const assert = require('node:assert/strict');
const { seed } = require('../src/seed.ts');

test('seed adds one', () => {
  assert.equal(seed(1), 2);
});
