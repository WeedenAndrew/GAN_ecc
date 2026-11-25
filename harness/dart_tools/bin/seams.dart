// ignore_for_file: deprecated_member_use
import 'dart:convert';
import 'dart:io';

import 'package:analyzer/dart/analysis/analysis_context_collection.dart';
import 'package:analyzer/dart/analysis/results.dart';
import 'package:analyzer/dart/ast/ast.dart';
import 'package:analyzer/dart/element/element.dart';
import 'package:path/path.dart' as p;
import 'slice.dart' as slice;

class Calls extends slice.Connections {
  final ResolvedUnitResult unit;
  final List<Map<String, Object>> calls;
  int offset = 0;
  Calls(super.declarations, super.edges, this.unit, this.calls);

  @override
  void visitNode(AstNode node) {
    final previous = offset;
    offset = node.offset;
    super.visitNode(node);
    offset = previous;
  }

  @override
  void connect(Element? element, {bool callers = false}) {
    super.connect(element, callers: callers);
    var id = slice.key(element);
    if (!declarations.containsKey(id) && element is ConstructorElement) {
      id = slice.key(element.enclosingElement3);
    }
    if (callers && owner != null && declarations.containsKey(id)) {
      calls.add({
        'caller': owner!,
        'callee': id!,
        'line': unit.lineInfo.getLocation(offset).lineNumber
      });
    }
  }
}

String signature(slice.Decl decl) {
  final e = decl.element;
  // Render semantic types and parameter names, never source or default values.
  if (e is ExecutableElement) {
    String parameter(ParameterElement v) =>
        '${v.isRequiredNamed ? 'required ' : ''}${v.type.getDisplayString(withNullability: true)} ${v.name}';
    final parts = e.parameters
        .where((v) => v.isRequiredPositional)
        .map(parameter)
        .toList();
    final named = e.parameters.where((v) => v.isNamed).map(parameter).toList();
    final optional = e.parameters
        .where((v) => v.isOptionalPositional)
        .map(parameter)
        .toList();
    if (named.isNotEmpty) parts.add('{${named.join(', ')}}');
    if (optional.isNotEmpty) parts.add('[${optional.join(', ')}]');
    final parameters = parts.join(', ');
    final generics = e.typeParameters.isEmpty
        ? ''
        : '<${e.typeParameters.map((t) => t.getDisplayString(withNullability: true)).join(', ')}>';
    return '${e.returnType.getDisplayString(withNullability: true)} ${decl.symbol}$generics($parameters)';
  }
  if (e is VariableElement)
    return '${e.type.getDisplayString(withNullability: true)} ${decl.symbol}';
  return 'type ${decl.symbol}';
}

Future<void> main(List<String> args) async {
  try {
    final root = p.normalize(p.absolute(args.single));
    final spans =
        jsonDecode(await stdin.transform(utf8.decoder).join()) as List;
    final collection = AnalysisContextCollection(includedPaths: [root]);
    final declarations = <String, slice.Decl>{};
    final units = <ResolvedUnitResult>[];
    final files = <String>{};
    for (final context in collection.contexts) {
      files.addAll(context.contextRoot.analyzedFiles().where((f) {
        final parts = p.split(p.relative(f, from: root));
        return f.endsWith('.dart') &&
            !f.endsWith('_test.dart') &&
            !parts.any((s) =>
                s == 'test' || s == 'integration_test' || s.startsWith('.'));
      }));
    }
    for (final file in files.toList()..sort()) {
      final result = await collection
          .contextFor(file)
          .currentSession
          .getResolvedUnit(file);
      if (result is! ResolvedUnitResult ||
          result.errors.any((e) => e.errorCode.errorSeverity.name == 'ERROR')) {
        throw StateError('cannot map unresolved source: $file');
      }
      units.add(result);
      result.unit.accept(slice.Declarations(result, declarations));
    }
    final changed = <String>{};
    for (final span in spans) {
      final matches = declarations.entries
          .where((e) =>
              p.equals(e.value.unit.path, p.join(root, span['file'])) &&
              (span['symbol'] == '*' || e.value.symbol == span['symbol'] ||
                  '${e.value.element.enclosingElement3?.displayName}.${e.value.element.displayName}' ==
                      span['symbol']))
          .toList();
      if (matches.length != 1 && span['symbol'] != '*')
        throw StateError('seam symbol must resolve once: ${span['symbol']}');
      changed.addAll(matches.map((e) => e.key));
    }
    final edges = {for (final id in declarations.keys) id: <String>{}};
    final calls = <Map<String, Object>>[];
    for (final unit in units) {
      unit.unit.accept(Calls(declarations, edges, unit, calls));
    }
    final selected = {...changed, for (final id in changed) ...edges[id]!};
    final entries = <Map<String, Object>>[];
    for (final id in selected) {
      final decl = declarations[id]!;
      entries.add({
        'file': decl.span(root)['file']!,
        'symbol': decl.symbol,
        'signature': signature(decl),
        'changed': changed.contains(id),
        'calls': calls
            .where((c) =>
                (c['caller'] == id || c['callee'] == id) &&
                (changed.contains(c['caller']) ||
                    changed.contains(c['callee'])))
            .map((c) => {
                  'file': declarations[c['caller']]!.span(root)['file'],
                  'caller': declarations[c['caller']]!.symbol,
                  'callee': declarations[c['callee']]!.symbol,
                  'line': c['line']
                })
            .toList()
      });
    }
    stdout.writeln(jsonEncode(entries));
  } catch (error) {
    stderr.writeln('seam map refused: $error');
    exitCode = 2;
  }
}
