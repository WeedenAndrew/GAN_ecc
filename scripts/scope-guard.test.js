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
    request('gan-generator', 'Read', 'harness/specs/wordcount/spec.md'),
    { env: EMPTY_ENV }
  );
  assert.deepEqual(result, { allowed: true });
});

test('denied read surfaces the policy reason verbatim', () => {
  const result = guard.evaluate(
    request('gan-verifier', 'Read', 'harness/specs/wordcount/run/impl/feature.py'),
    { env: EMPTY_ENV }
  );
  assert.equal(result.allowed, false);
  assert.equal(reason(result), POLICY.roles.verifier.deny[0].reason);
});

test('deny wins when a path also has an allow rule', () => {
  const role = structuredClone(POLICY.roles.generator);
  role.allow.push({ path: 'harness/specs/*/run/tests/**', mode: 'r' });

  const result = guard.decidePath(role, 'harness/specs/wordcount/run/tests/test_words.py', 'r');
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
    request('unknown-agent', 'Read', 'harness/specs/wordcount/spec.md'),
    { env: { GAN_ROLE: 'generator' } }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Unable to resolve active role from payload identity\./);
});

test('environment role is used only when payload identity is absent', () => {
  const result = guard.evaluate(
    { tool_name: 'Read', tool_input: { file_path: 'harness/specs/wordcount/run/tests/test_words.py' } },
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
    'harness/specs/wordcount/run/impl/feature.py',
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
    request('gan-generator', 'Read', 'harness/specs/wordcount/spec.md'),
    { env: EMPTY_ENV, policyPath }
  );
  assert.equal(result.allowed, false);
  assert.match(reason(result), /^Malformed policy:/);
});

test('unreadable policy file fails closed and says which failure occurred', () => {
  const result = guard.evaluate(
    request('gan-generator', 'Read', 'harness/specs/wordcount/spec.md'),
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
        'harness/specs/wordcount/run/impl/feature.py'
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
      input: JSON.stringify(request('gan-generator', 'Read', 'harness/specs/wordcount/spec.md')),
      encoding: 'utf8'
    }
  );

  assert.equal(child.status, 0);
  assert.equal(child.stdout, '');
  assert.equal(child.stderr, '');
});

// Payload shape captured from a live Claude Code subagent, 2026-10-17
// (harness/evidence/isolation-2026-10-17). agent_id is an opaque instance id;
// the role name arrives in agent_type. Before the policy read agent_type,
// every subagent call failed closed, including reads of the spec.
function liveRequest(agentType, toolName, toolInput) {
  return {
    agent_id: 'af4db21b067994da4',
    agent_type: agentType,
    hook_event_name: 'PreToolUse',
    tool_name: toolName,
    tool_input: toolInput
  };
}

test('live payload: role resolves from agent_type, not the opaque agent_id', () => {
  const allowed = guard.evaluate(
    liveRequest('gan-verifier', 'Read', { file_path: 'harness/specs/wordcount/spec.md' }),
    { env: EMPTY_ENV }
  );
  assert.deepEqual(allowed, { allowed: true });

  const denied = guard.evaluate(
    liveRequest('gan-verifier', 'Read', { file_path: 'harness/specs/wordcount/run/impl/feature.py' }),
    { env: EMPTY_ENV }
  );
  assert.equal(denied.allowed, false);
  assert.equal(reason(denied), POLICY.roles.verifier.deny[0].reason);
});

test('live payload: writes into the other side are denied', () => {
  const generator = guard.evaluate(
    liveRequest('gan-generator', 'Write',
      { file_path: 'harness/specs/wordcount/run/tests/probe.txt', content: 'x' }),
    { env: EMPTY_ENV }
  );
  assert.equal(generator.allowed, false);

  const verifier = guard.evaluate(
    liveRequest('gan-verifier', 'Write',
      { file_path: 'harness/specs/wordcount/run/impl/probe.txt', content: 'x' }),
    { env: EMPTY_ENV }
  );
  assert.equal(verifier.allowed, false);
});

test('hook registration covers every tool the guard can decide', () => {
  const tools = ['Read', 'Grep', 'Glob', 'Bash', 'Write', 'Edit', 'MultiEdit'];
  for (const file of ['.claude/settings.json', 'hooks/hooks.json']) {
    const config = JSON.parse(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'));
    const matcher = new RegExp(`^(?:${config.hooks.PreToolUse[0].matcher})$`);
    for (const tool of tools) {
      assert.equal(matcher.test(tool), true, `${file} matcher does not send ${tool} to the guard`);
    }
  }
});

// DoD v0 box 4, 2026-10-23: the grader role holds no Bash. Grading runs as
// plain processes outside any hook (run.sh, quest.sh), so a grader agent has
// no use for a shell. A Bash request is refused as a tool the role was never
// granted, not as an unscoped path.
test('grader role holds no Bash, and still reads the spec', () => {
  assert.deepEqual(POLICY.roles.grader.tools, ['Read']);

  const bash = guard.evaluate(
    { tool_name: 'Bash', tool_input: { command: 'python -m pytest' } },
    { env: { GAN_ROLE: 'grader' } }
  );
  assert.equal(bash.allowed, false);
  assert.match(reason(bash), /tool "Bash" is not granted to role "grader"/);

  const read = guard.evaluate(
    { tool_name: 'Read', tool_input: { file_path: 'harness/specs/wordcount/spec.md' } },
    { env: { GAN_ROLE: 'grader' } }
  );
  assert.deepEqual(read, { allowed: true });
});

// 2026-10-23: the reviewer may change models and effort only by proposal. It
// writes under review/ and nowhere else, and models.sh is denied with a
// reason that names the route a human takes.
test('reviewer writes proposals under review/ only, never models.sh or the harness', () => {
  const asReviewer = (tool, file) => guard.evaluate(
    { tool_name: tool, tool_input: { file_path: file, content: 'x' }, agent_type: 'gan-reviewer', agent_id: 'abc' },
    { env: EMPTY_ENV }
  );
  assert.deepEqual(asReviewer('Write', 'review/vincheck-normalize/models.proposed.sh'), { allowed: true });

  const models = asReviewer('Write', 'harness/models.sh');
  assert.equal(models.allowed, false);
  assert.match(reason(models), /only by proposal/);

  for (const file of ['harness/run.sh', 'harness/classify.py', 'harness/quest.sh', 'docs/notes.md']) {
    assert.equal(asReviewer('Write', file).allowed, false, `reviewer must not write ${file}`);
  }
  assert.deepEqual(asReviewer('Read', 'harness/models.sh'), { allowed: true });
});
