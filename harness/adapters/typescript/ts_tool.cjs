'use strict';
// Compiler-backed jobs for the TypeScript adapter, contract version 1.
// Reads one JSON request on stdin and prints one JSON reply on stdout.
const fs = require('node:fs');
const path = require('node:path');

const NL = String.fromCharCode(10);
const FALLBACK_TS = process.env.GAN_TYPESCRIPT_SOURCE ||
  'C:/Users/andre/Desktop/projects/Fantasy_Blackjack/frontend/node_modules/typescript';
const UNSAFE = ['=', ';', String.fromCharCode(34), String.fromCharCode(39), String.fromCharCode(96),
  NL, String.fromCharCode(13), '//', '/*', '{', '}'];
const SWAPS = {
  '+': '-', '-': '+', '*': '/', '/': '*', '%': '*',
  '<': '<=', '<=': '<', '>': '>=', '>=': '>',
  '===': '!==', '!==': '===', '==': '!=', '!=': '==',
  '&&': '||', '||': '&&',
};
const DEAD_CODES = { 7027: 'DEAD_CODE', 6133: 'UNUSED_DECLARATION' };
const TS_EXTENSIONS = ['.ts', '.tsx', '.mts', '.cts'];

class Fail extends Error {
  constructor(type, message) {
    super(message);
    this.type = type;
  }
}

function readRequest() {
  const text = fs.readFileSync(0, 'utf8');
  if (!text.trim()) return {};
  let value;
  try {
    value = JSON.parse(text);
  } catch (err) {
    throw new Fail('ValueError', 'request is not JSON: ' + err.message);
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Fail('ValueError', 'request must be a JSON object');
  }
  return value;
}

function projectOf(req) {
  const p = req.project;
  if (typeof p !== 'string' || !p) throw new Fail('ValueError', 'project is required');
  if (!path.isAbsolute(p)) throw new Fail('ValueError', 'project must be an absolute path');
  if (!fs.existsSync(p) || !fs.statSync(p).isDirectory()) throw new Fail('OSError', 'project does not exist: ' + p);
  return path.resolve(p);
}

function loadTs(project) {
  const dir = project ? path.join(project, 'node_modules', 'typescript') : FALLBACK_TS;
  if (!fs.existsSync(path.join(dir, 'package.json'))) {
    throw new Fail('RuntimeError', 'TypeScript compiler not found at ' + dir + (project ? '; run setup first' : ''));
  }
  return require(dir);
}

function toPosix(p) {
  return p.split(path.sep).join('/');
}

function relOf(project, fileName) {
  return toPosix(path.relative(project, path.resolve(fileName)));
}

function inside(rel) {
  return rel !== '' && !path.isAbsolute(rel) && rel !== '..' && !rel.startsWith('../');
}

function checkRel(file) {
  if (typeof file !== 'string' || !file) throw new Fail('ValueError', 'file must be a nonempty relative path');
  const norm = path.posix.normalize(file.split(path.win32.sep).join('/'));
  if (path.isAbsolute(file) || !inside(norm)) throw new Fail('ValueError', 'file must stay inside the project: ' + file);
  return norm;
}

function lineOf(sf, pos) {
  return sf.getLineAndCharacterOfPosition(pos).line + 1;
}

function loadConfig(ts, project, extra) {
  const base = toPosix(project);
  const configPath = ts.findConfigFile(base, ts.sys.fileExists, 'tsconfig.json');
  if (!configPath || relOf(project, configPath) !== 'tsconfig.json') {
    throw new Fail('ValueError', 'project has no tsconfig.json');
  }
  const read = ts.readConfigFile(configPath, ts.sys.readFile);
  if (read.error) return { fileNames: [], options: Object.assign({}, extra || {}), errors: [read.error] };
  const parsed = ts.parseJsonConfigFileContent(read.config, ts.sys, base);
  return {
    fileNames: parsed.fileNames.slice(),
    options: Object.assign({}, parsed.options, extra || {}),
    errors: parsed.errors || [],
  };
}

function makeProgram(ts, project, extra, overrides, extraRoots) {
  const cfg = loadConfig(ts, project, extra);
  const host = ts.createCompilerHost(cfg.options, true);
  if (overrides && overrides.size) {
    const getSourceFile = host.getSourceFile.bind(host);
    const readFile = host.readFile.bind(host);
    host.getSourceFile = (fileName, languageVersion, onError, shouldCreate) => {
      const key = relOf(project, fileName);
      if (overrides.has(key)) return ts.createSourceFile(fileName, overrides.get(key), languageVersion, true);
      return getSourceFile(fileName, languageVersion, onError, shouldCreate);
    };
    host.readFile = (fileName) => {
      const key = relOf(project, fileName);
      return overrides.has(key) ? overrides.get(key) : readFile(fileName);
    };
  }
  const roots = cfg.fileNames.slice();
  for (const extraRoot of extraRoots || []) {
    const key = relOf(project, extraRoot);
    if (!roots.some((r) => relOf(project, r) === key)) roots.push(toPosix(extraRoot));
  }
  const program = ts.createProgram(roots, cfg.options, host);
  return { program, configErrors: cfg.errors };
}

function projectFiles(program, project) {
  return program.getSourceFiles().filter((sf) => {
    const rel = relOf(project, sf.fileName);
    return !sf.isDeclarationFile && inside(rel) && !('/' + rel).includes('/node_modules/');
  });
}

function collectDecls(ts, project, files) {
  const decls = [];
  const byNode = new Map();
  const add = (sf, file, spanNode, key, symbol, kind) => {
    const start = spanNode.getStart(sf);
    const rec = {
      file, symbol, kind, sf, key,
      first: lineOf(sf, start),
      last: lineOf(sf, Math.max(start, spanNode.getEnd() - 1)),
    };
    decls.push(rec);
    byNode.set(key, rec);
  };
  for (const sf of files) {
    const file = relOf(project, sf.fileName);
    for (const stmt of sf.statements) {
      if (ts.isFunctionDeclaration(stmt) && stmt.name) {
        add(sf, file, stmt, stmt, stmt.name.text, 'function');
      } else if (ts.isClassDeclaration(stmt) && stmt.name) {
        const owner = stmt.name.text;
        add(sf, file, stmt, stmt, owner, 'class');
        for (const member of stmt.members) {
          if (ts.isConstructorDeclaration(member)) {
            add(sf, file, member, member, owner + '.constructor', 'method');
          } else if (member.name && (ts.isIdentifier(member.name) || ts.isPrivateIdentifier(member.name))) {
            let kind = null;
            if (ts.isMethodDeclaration(member)) kind = 'method';
            else if (ts.isPropertyDeclaration(member)) kind = 'property';
            else if (ts.isGetAccessorDeclaration(member)) kind = 'get';
            else if (ts.isSetAccessorDeclaration(member)) kind = 'set';
            if (kind) add(sf, file, member, member, owner + '.' + member.name.text, kind);
          }
        }
      } else if (ts.isInterfaceDeclaration(stmt)) {
        add(sf, file, stmt, stmt, stmt.name.text, 'interface');
      } else if (ts.isTypeAliasDeclaration(stmt)) {
        add(sf, file, stmt, stmt, stmt.name.text, 'type');
      } else if (ts.isEnumDeclaration(stmt)) {
        add(sf, file, stmt, stmt, stmt.name.text, 'enum');
      } else if (ts.isVariableStatement(stmt)) {
        for (const d of stmt.declarationList.declarations) {
          if (ts.isIdentifier(d.name)) add(sf, file, stmt, d, d.name.text, 'variable');
        }
      }
    }
  }
  return { decls, byNode };
}

function resolveRecs(ts, checker, byNode, node) {
  let sym = checker.getSymbolAtLocation(node);
  if (!sym) return [];
  if (sym.flags & ts.SymbolFlags.Alias) {
    try {
      sym = checker.getAliasedSymbol(sym);
    } catch (err) {
      return [];
    }
  }
  const out = [];
  for (const d of sym.declarations || []) {
    const rec = byNode.get(d);
    if (rec && !out.includes(rec)) out.push(rec);
  }
  return out;
}

function analyze(ts, project) {
  const built = makeProgram(ts, project);
  const checker = built.program.getTypeChecker();
  const files = projectFiles(built.program, project);
  const { decls, byNode } = collectDecls(ts, project, files);
  const edges = new Map(decls.map((d) => [d, new Set()]));
  const calls = [];
  const callKeys = new Set();
  for (const rec of decls) {
    const visit = (n) => {
      if (n !== rec.key && byNode.has(n)) return;
      if (ts.isIdentifier(n)) {
        for (const t of resolveRecs(ts, checker, byNode, n)) {
          if (t !== rec) {
            edges.get(rec).add(t);
            edges.get(t).add(rec);
          }
        }
      }
      if (ts.isCallExpression(n) || ts.isNewExpression(n)) {
        let target = n.expression;
        if (ts.isPropertyAccessExpression(target)) target = target.name;
        if (ts.isIdentifier(target) || ts.isPrivateIdentifier(target)) {
          const line = lineOf(rec.sf, n.getStart(rec.sf));
          for (const t of resolveRecs(ts, checker, byNode, target)) {
            if (t === rec) continue;
            const key = rec.file + '|' + rec.symbol + '|' + t.file + '|' + t.symbol + '|' + line;
            if (callKeys.has(key)) continue;
            callKeys.add(key);
            calls.push({ caller: rec, callee: t, file: rec.file, line });
          }
        }
      }
      ts.forEachChild(n, visit);
    };
    visit(rec.key);
  }
  return { decls, byNode, edges, calls };
}

function findRecs(ctx, target) {
  if (!target || typeof target !== 'object') throw new Fail('ValueError', 'each target needs file and symbol');
  const file = checkRel(target.file);
  if (typeof target.symbol !== 'string' || !target.symbol) throw new Fail('ValueError', 'symbol must be a nonempty string');
  const recs = ctx.decls.filter((d) => d.file === file && d.symbol === target.symbol);
  if (!recs.length) throw new Fail('ValueError', 'unresolved symbol ' + target.symbol + ' in ' + file);
  return recs;
}

function byPosition(a, b) {
  if (a.file < b.file) return -1;
  if (a.file > b.file) return 1;
  return a.first - b.first;
}

function spanList(recs) {
  const seen = new Set();
  const out = [];
  for (const rec of recs) {
    const key = rec.file + '|' + rec.symbol + '|' + rec.first + '|' + rec.last;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ file: rec.file, symbol: rec.symbol, first: rec.first, last: rec.last });
  }
  out.sort(byPosition);
  return out;
}

function slice(req) {
  const project = projectOf(req);
  const ts = loadTs(project);
  const targets = Array.isArray(req.edits) ? req.edits : [{ file: req.file, symbol: req.symbol }];
  if (!targets.length) throw new Fail('ValueError', 'edits must not be empty');
  const rings = req.rings === undefined || req.rings === null ? 1 : req.rings;
  if (!Number.isInteger(rings) || rings < 0) throw new Fail('ValueError', 'rings must be a nonnegative integer');
  const ctx = analyze(ts, project);
  const chosen = new Set();
  let frontier = [];
  for (const t of targets) {
    for (const rec of findRecs(ctx, t)) {
      if (!chosen.has(rec)) {
        chosen.add(rec);
        frontier.push(rec);
      }
    }
  }
  for (let ring = 0; ring < rings; ring++) {
    const next = [];
    for (const rec of frontier) {
      for (const other of ctx.edges.get(rec)) {
        if (!chosen.has(other)) {
          chosen.add(other);
          next.push(other);
        }
      }
    }
    frontier = next;
  }
  return { spans: spanList(chosen) };
}

function safeSig(text) {
  if (!text || UNSAFE.some((u) => text.includes(u))) return false;
  const open = '([<';
  const close = ')]>';
  const stack = [];
  for (const ch of text) {
    if (open.includes(ch)) stack.push(ch);
    else if (close.includes(ch) && stack.pop() !== open[close.indexOf(ch)]) return false;
  }
  return stack.length === 0;
}

function paramText(p, sf, typed) {
  let text = p.name.getText(sf);
  if (p.dotDotDotToken) text = '...' + text;
  if (p.questionToken || p.initializer) text += '?';
  if (typed && p.type) text += ': ' + p.type.getText(sf);
  return text;
}

function callable(name, fn, sf, typed) {
  const generics = typed && fn.typeParameters && fn.typeParameters.length
    ? '<' + fn.typeParameters.map((t) => t.name.text).join(', ') + '>' : '';
  const ret = typed && fn.type ? ': ' + fn.type.getText(sf) : '';
  return name + generics + '(' + fn.parameters.map((p) => paramText(p, sf, typed)).join(', ') + ')' + ret;
}

function signatureOf(ts, rec) {
  const node = rec.key;
  const sf = rec.sf;
  const name = rec.symbol;
  const options = [];
  for (const typed of [true, false]) {
    if (rec.kind === 'function' || rec.kind === 'method') options.push(callable(name, node, sf, typed));
    else if (rec.kind === 'get') options.push('get ' + callable(name, node, sf, typed));
    else if (rec.kind === 'set') options.push('set ' + callable(name, node, sf, typed));
    else if (rec.kind === 'variable' && node.initializer &&
      (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer))) {
      options.push(callable(name, node.initializer, sf, typed));
    } else if (rec.kind === 'variable' || rec.kind === 'property') {
      options.push(typed && node.type ? name + ': ' + node.type.getText(sf) : name);
    } else options.push(rec.kind + ' ' + name);
  }
  for (const text of options) if (safeSig(text)) return text;
  throw new Fail('ValueError', 'cannot render a body-free signature for ' + rec.symbol + ' in ' + rec.file);
}

function seams(req) {
  const project = projectOf(req);
  const ts = loadTs(project);
  if (!Array.isArray(req.spans) || !req.spans.length) throw new Fail('ValueError', 'spans must be a nonempty list');
  const ctx = analyze(ts, project);
  const changed = new Map();
  for (const span of req.spans) {
    const flag = span && typeof span.changed === 'boolean' ? span.changed : true;
    for (const rec of findRecs(ctx, span)) changed.set(rec, (changed.get(rec) || false) || flag);
  }
  const requested = new Set(changed.keys());
  for (const call of ctx.calls) {
    if (requested.has(call.callee) && !changed.has(call.caller)) changed.set(call.caller, false);
    if (requested.has(call.caller) && !changed.has(call.callee)) changed.set(call.callee, false);
  }
  const recs = Array.from(changed.keys()).sort(byPosition);
  const entries = recs.map((rec) => ({
    file: rec.file,
    symbol: rec.symbol,
    signature: signatureOf(ts, rec),
    changed: changed.get(rec) === true,
    calls: ctx.calls
      .filter((c) => c.caller === rec && changed.has(c.callee))
      .map((c) => ({ file: c.file, caller: c.caller.symbol, callee: c.callee.symbol, line: c.line })),
  }));
  return { entries };
}

function blameOf(file) {
  const f = '/' + file;
  const tester = f.includes('/test/') || f.includes('/tests/') || f.includes('/__tests__/') ||
    f.includes('.test.') || f.includes('.spec.');
  return tester ? 'tester' : 'builder';
}

function locate(ts, project, d) {
  let message = ts.flattenDiagnosticMessageText(d.messageText, NL);
  if (d.file && typeof d.start === 'number') {
    const rel = relOf(project, d.file.fileName);
    if (inside(rel)) return { file: rel, line: lineOf(d.file, d.start), message };
    message = d.file.fileName + ': ' + message;
  }
  return { file: 'tsconfig.json', line: 1, message };
}

function compile(req) {
  const project = projectOf(req);
  const ts = loadTs(project);
  const extraRoots = [];
  if (req.files !== undefined && req.files !== null) {
    if (!Array.isArray(req.files)) throw new Fail('ValueError', 'files must be a list of relative paths');
    for (const f of req.files) {
      const rel = checkRel(f);
      const abs = path.join(project, rel);
      if (TS_EXTENSIONS.includes(path.extname(rel)) && fs.existsSync(abs) && fs.statSync(abs).isFile()) {
        extraRoots.push(abs);
      }
    }
  }
  const built = makeProgram(ts, project, null, null, extraRoots);
  const errors = [];
  const seen = new Set();
  for (const d of built.configErrors.concat(ts.getPreEmitDiagnostics(built.program))) {
    if (d.category !== ts.DiagnosticCategory.Error) continue;
    const r = locate(ts, project, d);
    const item = {
      kind: 'CONTRACT', blame: blameOf(r.file), file: r.file, line: r.line,
      message: r.message, code: 'TS' + d.code,
    };
    const key = item.file + '|' + item.line + '|' + item.code + '|' + item.message;
    if (seen.has(key)) continue;
    seen.add(key);
    errors.push(item);
  }
  return { errors };
}

function candidates(ts, fileName, text) {
  const sf = ts.createSourceFile(fileName, text, ts.ScriptTarget.Latest, true);
  const found = [];
  const visit = (node) => {
    if (ts.isBinaryExpression(node)) {
      const op = node.operatorToken;
      const start = op.getStart(sf);
      const end = op.getEnd();
      const original = text.slice(start, end);
      if (Object.prototype.hasOwnProperty.call(SWAPS, original)) {
        found.push({ start, end, original, replacement: SWAPS[original] });
      }
    } else if (ts.isNumericLiteral(node)) {
      const original = node.getText(sf);
      if (original.length && original.split('').every((c) => c >= '0' && c <= '9')) {
        const value = Number(original);
        if (Number.isSafeInteger(value + 1)) {
          found.push({ start: node.getStart(sf), end: node.getEnd(), original, replacement: String(value + 1) });
        }
      }
    } else if (node.kind === ts.SyntaxKind.TrueKeyword || node.kind === ts.SyntaxKind.FalseKeyword) {
      const original = node.getText(sf);
      found.push({ start: node.getStart(sf), end: node.getEnd(), original, replacement: original === 'true' ? 'false' : 'true' });
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  found.sort((a, b) => a.start - b.start);
  return found.map((c) => ({
    source: text.slice(0, c.start) + c.replacement + text.slice(c.end),
    what: 'line ' + lineOf(sf, c.start) + ': ' + c.original + ' -> ' + c.replacement,
  }));
}

function unique(list, original) {
  const seen = new Set([original]);
  return list.filter((m) => {
    if (seen.has(m.source)) return false;
    seen.add(m.source);
    return true;
  });
}

function errorCount(ts, built) {
  return built.configErrors.concat(ts.getPreEmitDiagnostics(built.program))
    .filter((d) => d.category === ts.DiagnosticCategory.Error).length;
}

function mutants(req) {
  const limit = req.limit === undefined || req.limit === null ? 40 : req.limit;
  if (!Number.isInteger(limit) || limit < 0) throw new Fail('ValueError', 'limit must be a nonnegative integer');
  if (req.project === undefined || req.project === null) {
    if (typeof req.source !== 'string') throw new Fail('ValueError', 'mutants needs file with project, or source');
    const ts = loadTs(null);
    return { mutants: unique(candidates(ts, 'source.ts', req.source), req.source).slice(0, limit) };
  }
  const project = projectOf(req);
  const ts = loadTs(project);
  const file = checkRel(req.file);
  const abs = path.join(project, file);
  if (!fs.existsSync(abs) || !fs.statSync(abs).isFile()) throw new Fail('ValueError', 'file not found: ' + file);
  const text = fs.readFileSync(abs, 'utf8');
  const baseline = errorCount(ts, makeProgram(ts, project, null, null, [abs]));
  const out = [];
  for (const m of unique(candidates(ts, toPosix(abs), text), text)) {
    if (out.length >= limit) break;
    const overrides = new Map([[file, m.source]]);
    const count = errorCount(ts, makeProgram(ts, project, null, overrides, [abs]));
    if (count <= baseline) out.push(m);
    else process.stderr.write('dropped non-compiling mutant: ' + m.what + NL);
  }
  return { mutants: out };
}

function dead(req) {
  const project = projectOf(req);
  const ts = loadTs(project);
  const file = checkRel(req.file);
  const abs = path.join(project, file);
  if (!fs.existsSync(abs) || !fs.statSync(abs).isFile()) throw new Fail('ValueError', 'file not found: ' + file);
  const before = fs.readFileSync(abs);
  const inspect = { noUnusedLocals: true, noUnusedParameters: true, allowUnreachableCode: false };
  const built = makeProgram(ts, project, inspect, null, [abs]);
  const diagnostics = [];
  for (const d of ts.getPreEmitDiagnostics(built.program)) {
    if (!d.file || typeof d.start !== 'number' || relOf(project, d.file.fileName) !== file) continue;
    const kind = DEAD_CODES[d.code];
    if (!kind) continue;
    const r = locate(ts, project, d);
    diagnostics.push({ code: kind, kind, file, line: r.line, message: r.message });
  }
  if (!fs.readFileSync(abs).equals(before)) throw new Fail('RuntimeError', 'inspection changed ' + file);
  const reply = { diagnostics };
  if (req.apply === true) {
    if (diagnostics.some((d) => d.code === 'DEAD_CODE')) {
      throw new Fail('RuntimeError', 'dead apply is not supported by this adapter; source left unchanged');
    }
    reply.removed = 0;
  }
  return reply;
}

const JOBS = { slice, seams, compile, check: compile, mutants, dead };

function main() {
  const job = process.argv[2];
  let out;
  let code = 0;
  try {
    if (!Object.prototype.hasOwnProperty.call(JOBS, job)) throw new Fail('ValueError', 'unknown job: ' + job);
    out = JOBS[job](readRequest());
  } catch (err) {
    let type = 'RuntimeError';
    if (err instanceof Fail) type = err.type;
    else if (err && typeof err.code === 'string' && err.syscall) type = 'OSError';
    process.stderr.write(String((err && err.stack) || err) + NL);
    out = { error: { type, message: String((err && err.message) || err) } };
    code = 2;
  }
  process.stdout.write(JSON.stringify(out));
  process.exitCode = code;
}

main();
