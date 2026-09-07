'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');

const guard = require('./scope-guard');
const POLICY = JSON.parse(fs.readFileSync(guard.DEFAULT_POLICY_PATH, 'utf8'));
const EMPTY_ENV = Object.freeze({});

function request(agentId, toolName, filePath) {
  return {
    agent_id: agentId,
    tool_name: toolName,
    tool_input: { file_path: filePath }
  };
}

function reason(result) {
  return result.response.hookSpecificOutput.permissionDecisionReason;
}

test('allows a generator to read the real spec policy path', () => {
  const result = guard.evaluate(
    request('gan-generator', 'Read', 'specs/wordcount/spec.md'),
    { env: EMPTY_ENV }
  );
  assert.deepEqual(result, { allowed: true });
});

test('denied read surfaces the policy reason verbatim', () => {
  const result = guard.evaluate(
    request('gan-verifier', 'Read', 'specs/wordcount/run/impl/feature.py'),
    { env: EMPTY_ENV }
  );
  assert.equal(result.allowed, false);
  assert.equal(reason(result), POLICY.roles.verifier.deny[0].reason);
});

test('deny wins when a path also has an allow rule', () => {
  const role = structuredClone(POLICY.roles.generator);
  role.allow.push({ path: 'specs/*/run/tests/**', mode: 'r' });

  const result = guard.decidePath(role, 'specs/wordcount/run/tests/test_words.py', 'r');
  assert.equal(result.allowed, false);
  assert.equal(reason(result), POLICY.roles.generator.deny[0].reason);
});

test('unmatched path is denied with an explicit default-deny reason', () => {
  const result = guard.evaluate(
    request('gan-generator', 'Read', 'README.md'),
    { env: EMPTY_ENV }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Default-deny:/);
});

test('unresolvable role is denied', () => {
  const result = guard.evaluate(
    request('unknown-agent', 'Read', 'specs/wordcount/spec.md'),
    { env: { GAN_ROLE: 'generator' } }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Unable to resolve active role from payload identity\./);
});

test('environment role is used only when payload identity is absent', () => {
  const result = guard.evaluate(
    { tool_name: 'Read', tool_input: { file_path: 'specs/wordcount/run/tests/test_words.py' } },
    { env: { GAN_ROLE: 'verifier' } }
  );
  assert.deepEqual(result, { allowed: true });
});

test('role source order and payload fields come from policy data', () => {
  const policy = structuredClone(POLICY);
  policy.role_resolution.order = [
    { source: 'env', name: 'SELECTED_ROLE' },
    { source: 'payload', fields: ['custom_identity'] }
  ];

  const result = guard.resolveRole(
    policy,
    { custom_identity: 'gan-generator' },
    { SELECTED_ROLE: 'verifier' }
  );
  assert.deepEqual(result, { roleName: 'verifier' });
});

test('read mode is not blocked by a write-only deny', () => {
  const result = guard.decidePath(
    POLICY.roles.reviewer,
    'specs/wordcount/run/impl/feature.py',
    'r'
  );
  assert.deepEqual(result, { allowed: true });
});

test('single-star stays within a segment and double-star crosses segments', () => {
  assert.equal(guard.globMatches('specs/*/spec.md', 'specs/wordcount/spec.md'), true);
  assert.equal(guard.globMatches('specs/*/spec.md', 'specs/group/wordcount/spec.md'), false);
  assert.equal(guard.globMatches('specs/*/run/impl/**', 'specs/wordcount/run/impl/a/b.py'), true);
});

test('malformed policy file fails closed and says which failure occurred', t => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'scope-guard-test-'));
  const policyPath = path.join(directory, 'scopes.json');
  fs.writeFileSync(policyPath, '{not json', 'utf8');
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));

  const result = guard.evaluate(
    request('gan-generator', 'Read', 'specs/wordcount/spec.md'),
    { env: EMPTY_ENV, policyPath }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Malformed policy:/);
});

test('unreadable policy file fails closed and says which failure occurred', () => {
  const result = guard.evaluate(
    request('gan-generator', 'Read', 'specs/wordcount/spec.md'),
    { env: EMPTY_ENV, policyPath: path.join(os.tmpdir(), 'missing-scope-policy.json') }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Unreadable policy:/);
});

test('unparseable request fails closed and says which failure occurred', () => {
  const result = guard.evaluate('{not json', { env: EMPTY_ENV });
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Unparseable request:/);
});

test('CLI denial uses the PreToolUse protocol and exits zero', () => {
  const child = spawnSync(
    process.execPath,
    [path.join(__dirname, 'scope-guard.js')],
    {
      cwd: path.join(__dirname, '..'),
      env: {},
      input: JSON.stringify(request(
        'gan-verifier',
        'Read',
        'specs/wordcount/run/impl/feature.py'
      )),
      encoding: 'utf8'
    }
  );

  assert.equal(child.status, 0);
  assert.equal(child.stderr, '');
  const output = JSON.parse(child.stdout);
  assert.deepEqual(output, {
    hookSpecificOutput: {
      hookEventName: 'PreToolUse',
      permissionDecision: 'deny',
      permissionDecisionReason: POLICY.roles.verifier.deny[0].reason
    }
  });
});

test('CLI allow is silent and exits zero', () => {
  const child = spawnSync(
    process.execPath,
    [path.join(__dirname, 'scope-guard.js')],
    {
      cwd: path.join(__dirname, '..'),
      env: {},
      input: JSON.stringify(request('gan-generator', 'Read', 'specs/wordcount/spec.md')),
      encoding: 'utf8'
    }
  );

  assert.equal(child.status, 0);
  assert.equal(child.stdout, '');
  assert.equal(child.stderr, '');
});
