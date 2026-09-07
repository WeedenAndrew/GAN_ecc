#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');

const DEFAULT_POLICY_PATH = path.join(__dirname, '..', 'policy', 'scopes.json');
const TOOL_MODES = new Map([
  ['read', 'r'],
  ['grep', 'r'],
  ['glob', 'r'],
  ['bash', 'r'],
  ['write', 'w'],
  ['edit', 'w'],
  ['multiedit', 'w']
]);

function isObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function deny(reason) {
  return {
    allowed: false,
    response: {
      hookSpecificOutput: {
        hookEventName: 'PreToolUse',
        permissionDecision: 'deny',
        permissionDecisionReason: reason
      }
    }
  };
}

function validatePolicy(policy) {
  if (!isObject(policy)) throw new Error('root must be an object');
  if (!isObject(policy.roles) || Object.keys(policy.roles).length === 0) {
    throw new Error('roles must be a non-empty object');
  }

  const resolution = policy.role_resolution;
  if (!isObject(resolution)) throw new Error('role_resolution must be an object');
  if (!Array.isArray(resolution.order) || resolution.order.length === 0) {
    throw new Error('role_resolution.order must be a non-empty array');
  }
  if (!isObject(resolution.agent_map)) {
    throw new Error('role_resolution.agent_map must be an object');
  }
  if (resolution.unresolved !== 'deny') {
    throw new Error('role_resolution.unresolved must be "deny"');
  }

  for (const source of resolution.order) {
    if (!isObject(source)) throw new Error('role resolution source must be an object');
    if (source.source === 'payload') {
      if (!Array.isArray(source.fields) || source.fields.length === 0 ||
          source.fields.some(field => typeof field !== 'string' || !field)) {
        throw new Error('payload source fields must be non-empty strings');
      }
    } else if (source.source === 'env') {
      if (typeof source.name !== 'string' || !source.name) {
        throw new Error('environment source name must be a non-empty string');
      }
    } else {
      throw new Error(`unsupported role resolution source: ${String(source.source)}`);
    }
  }

  for (const [name, role] of Object.entries(policy.roles)) {
    if (!isObject(role)) throw new Error(`role ${name} must be an object`);
    if (!Array.isArray(role.tools) || !Array.isArray(role.allow) || !Array.isArray(role.deny)) {
      throw new Error(`role ${name} must contain tools, allow, and deny arrays`);
    }
    for (const rule of [...role.allow, ...role.deny]) {
      if (!isObject(rule) || typeof rule.path !== 'string' || !rule.path) {
        throw new Error(`role ${name} contains a rule without a path`);
      }
      if (rule.mode !== undefined && !['r', 'w', 'rw'].includes(rule.mode)) {
        throw new Error(`role ${name} contains an invalid mode`);
      }
    }
    for (const rule of role.deny) {
      if (typeof rule.reason !== 'string' || !rule.reason) {
        throw new Error(`role ${name} contains a deny rule without a reason`);
      }
    }
  }
}

function loadPolicy(policyPath = DEFAULT_POLICY_PATH) {
  let text;
  try {
    text = fs.readFileSync(policyPath, 'utf8');
  } catch (error) {
    return { error: `Unreadable policy: ${error.message}` };
  }

  try {
    const policy = JSON.parse(text);
    validatePolicy(policy);
    return { policy };
  } catch (error) {
    return { error: `Malformed policy: ${error.message}` };
  }
}

function parseRequest(rawInput) {
  let request;
  try {
    request = typeof rawInput === 'string' ? JSON.parse(rawInput) : rawInput;
  } catch (error) {
    return { error: `Unparseable request: ${error.message}` };
  }

  if (!isObject(request) || typeof request.tool_name !== 'string' ||
      !request.tool_name || !isObject(request.tool_input)) {
    return { error: 'Unparseable request: expected tool_name and tool_input' };
  }
  return { request };
}

const SOURCE_READERS = {
  payload(source, request) {
    for (const field of source.fields) {
      const value = request[field];
      if (typeof value === 'string' && value.trim()) {
        return { present: true, value: value.trim() };
      }
    }
    return { present: false };
  },

  env(source, _request, env) {
    const value = env[source.name];
    return typeof value === 'string' && value.trim()
      ? { present: true, value: value.trim() }
      : { present: false };
  }
};

function resolveRole(policy, request, env = process.env) {
  const resolution = policy.role_resolution;
  for (const source of resolution.order) {
    const reader = SOURCE_READERS[source.source];
    if (!reader) return { error: `Unsupported role resolution source: ${source.source}` };

    const candidate = reader(source, request, env);
    if (!candidate.present) continue;

    const roleName = resolution.agent_map[candidate.value] || candidate.value;
    if (Object.hasOwn(policy.roles, roleName)) return { roleName };
    return { error: `Unable to resolve active role from ${source.source} identity.` };
  }

  return { error: 'Unable to resolve active role; policy requires deny.' };
}

function expandBraces(pattern) {
  const match = pattern.match(/\{([^{}]+)\}/);
  if (!match) return [pattern];
  const before = pattern.slice(0, match.index);
  const after = pattern.slice(match.index + match[0].length);
  return match[1].split(',').flatMap(part => expandBraces(before + part + after));
}

function globRegex(pattern) {
  let source = '^';
  for (let index = 0; index < pattern.length; index += 1) {
    const char = pattern[index];
    if (char === '*' && pattern[index + 1] === '*') {
      source += '.*';
      index += 1;
    } else if (char === '*') {
      source += '[^/]*';
    } else {
      source += /[.+^${}()|[\]\\]/.test(char) ? `\\${char}` : char;
    }
  }
  return new RegExp(`${source}$`);
}

function globMatches(pattern, requestedPath) {
  return expandBraces(pattern).some(expanded => globRegex(expanded).test(requestedPath));
}

function modeMatches(ruleMode, requestedMode) {
  return ruleMode === undefined || ruleMode === 'rw' || ruleMode === requestedMode;
}

function decidePath(role, requestedPath, requestedMode) {
  const denied = role.deny.find(rule =>
    modeMatches(rule.mode, requestedMode) && globMatches(rule.path, requestedPath));
  if (denied) return deny(denied.reason);

  const allowed = role.allow.some(rule =>
    modeMatches(rule.mode, requestedMode) && globMatches(rule.path, requestedPath));
  if (allowed) return { allowed: true };

  return deny(`Default-deny: path "${requestedPath}" matches no allow rule for this role and mode.`);
}

function normalizeRequestedPath(value, cwd) {
  if (typeof value !== 'string' || !value.trim() || value.includes('\0')) return null;
  let candidate = value.trim();
  if (path.isAbsolute(candidate)) candidate = path.relative(cwd, candidate);
  candidate = path.posix.normalize(candidate.replace(/\\/g, '/'));
  return candidate.replace(/^\.\//, '');
}

function requestedPaths(request, cwd) {
  const input = request.tool_input;
  if (request.tool_name.toLowerCase() === 'multiedit') {
    if (!Array.isArray(input.edits) || input.edits.length === 0) return null;
    const paths = input.edits.map(edit =>
      isObject(edit) ? normalizeRequestedPath(edit.file_path, cwd) : null);
    return paths.every(Boolean) ? paths : null;
  }

  const value = input.file_path !== undefined ? input.file_path : input.path;
  const normalized = normalizeRequestedPath(value, cwd);
  return normalized ? [normalized] : null;
}

function evaluate(rawInput, options = {}) {
  const parsed = parseRequest(rawInput);
  if (parsed.error) return deny(parsed.error);

  const loaded = loadPolicy(options.policyPath || DEFAULT_POLICY_PATH);
  if (loaded.error) return deny(loaded.error);

  const resolved = resolveRole(loaded.policy, parsed.request, options.env || process.env);
  if (resolved.error) return deny(resolved.error);

  const role = loaded.policy.roles[resolved.roleName];
  const grantedTool = role.tools.find(tool =>
    tool.toLowerCase() === parsed.request.tool_name.toLowerCase());
  if (!grantedTool) {
    return deny(`Default-deny: tool "${parsed.request.tool_name}" is not granted to role "${resolved.roleName}".`);
  }

  const mode = TOOL_MODES.get(grantedTool.toLowerCase());
  if (!mode) return deny(`Unparseable request: unsupported tool "${grantedTool}".`);

  const paths = requestedPaths(parsed.request, options.cwd || process.cwd());
  if (!paths) return deny(`Unparseable request: ${grantedTool} request has no usable path.`);

  for (const requestedPath of paths) {
    const decision = decidePath(role, requestedPath, mode);
    if (!decision.allowed) return decision;
  }
  return { allowed: true };
}

function main() {
  let rawInput;
  try {
    rawInput = fs.readFileSync(0, 'utf8');
  } catch (error) {
    process.stdout.write(JSON.stringify(deny(`Unparseable request: ${error.message}`).response));
    return;
  }

  const result = evaluate(rawInput);
  if (!result.allowed) process.stdout.write(JSON.stringify(result.response));
}

if (require.main === module) main();

module.exports = {
  DEFAULT_POLICY_PATH,
  decidePath,
  evaluate,
  globMatches,
  loadPolicy,
  resolveRole
};
