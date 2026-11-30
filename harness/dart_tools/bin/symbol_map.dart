// Planning snapshot using the edit adapter's declaration, connection and seam code.
// ignore_for_file: deprecated_member_use
import 'dart:convert';
import 'dart:io';
import 'package:analyzer/dart/analysis/analysis_context_collection.dart';
import 'package:analyzer/dart/analysis/results.dart';
import 'package:analyzer/dart/ast/ast.dart';
import 'package:analyzer/dart/element/element.dart';
import 'package:path/path.dart' as p;
import 'slice.dart' as slice;
import 'seams.dart' as seams;

String name(slice.Decl d) {
  final parent = d.element.enclosingElement3;
  if (parent is InterfaceElement && d.element is! ConstructorElement) {
    return '${parent.displayName}.${d.symbol}';
  }
  return d.symbol;
}

class MapEdges extends slice.Connections {
  final String root;
  final ResolvedUnitResult unit;
  final List<Map<String, Object>> rows;
  int line = 1;
  MapEdges(super.declarations, super.edges, this.root, this.unit, this.rows);

  Map<String, Object> ref(String id) => {
    'file': declarations[id]!.span(root)['file']!,
    'name': name(declarations[id]!)
  };

  @override
  void visitNode(AstNode node) {
    final previous = line;
    line = unit.lineInfo.getLocation(node.offset).lineNumber;
    if (owner != null && node is MethodInvocation && node.methodName.staticElement == null) {
      rows.add({'kind': 'call', 'source': ref(owner!), 'target': 'unknown', 'line': line});
    }
    if (owner != null && node is FunctionExpressionInvocation) {
      rows.add({'kind': 'call', 'source': ref(owner!), 'target': 'unknown', 'line': line});
    }
    super.visitNode(node);
    line = previous;
  }

  @override
  void connect(Element? element, {bool callers = false}) {
    super.connect(element, callers: callers);
    if (owner == null) return;
    var id = slice.key(element);
    if (!declarations.containsKey(id) && element is ConstructorElement) {
      id = slice.key(element.enclosingElement3);
    }
    rows.add({
      'kind': callers ? 'call' : 'signature_type',
      'source': ref(owner!),
      'target': declarations.containsKey(id) ? ref(id!) : 'unknown',
      'line': line
    });
  }
}

Future<void> main(List<String> args) async {
  try {
    final root = p.normalize(p.absolute(args.single));
    final changed = (jsonDecode(await stdin.transform(utf8.decoder).join()) as List).cast<String>().toSet();
    final collection = AnalysisContextCollection(includedPaths: [root]);
    final declarations = <String, slice.Decl>{};
    final units = <ResolvedUnitResult>[];
    final files = <String>{};
    for (final context in collection.contexts) {
      files.addAll(context.contextRoot.analyzedFiles().where((f) {
        final parts = p.split(p.relative(f, from: root));
        return f.endsWith('.dart') && !f.endsWith('_test.dart') &&
          !parts.any((s) => s == 'test' || s == 'tests' || s == 'run' || s == 'integration_test' || s == 'build' || s.startsWith('.'));
      }));
    }
    // Analyzer resolves dependencies to identify references. Only changed units
    // are materialized into new symbol/edge records below.
    for (final file in files.toList()..sort()) {
      final unit = await collection.contextFor(file).currentSession.getResolvedUnit(file);
      if (unit is! ResolvedUnitResult) {
        throw StateError('cannot map unresolved source: $file');
      }
      units.add(unit);
      unit.unit.accept(slice.Declarations(unit, declarations));
    }
    final edges = {for (final id in declarations.keys) id: <String>{}};
    final output = <String, Object>{};
    final resolved = <String, Object>{};
    for (final unit in units) {
      final file = p.relative(unit.path, from: root).replaceAll('\\', '/');
      final rows = <Map<String, Object>>[];
      unit.unit.accept(MapEdges(declarations, edges, root, unit, rows));
      for (final directive in unit.unit.directives.whereType<ImportDirective>()) {
        rows.add({'kind': 'import', 'source': {'file': file, 'name': ''},
          'target': 'unknown', 'module': directive.uri.stringValue ?? '',
          'line': unit.lineInfo.getLocation(directive.offset).lineNumber});
      }
      resolved[file] = rows;
      if (!changed.contains(file)) continue;
      output[file] = {
        'symbols': declarations.values.where((d) => p.equals(d.unit.path, unit.path)).map((d) => {
          'name': name(d), 'kind': d.element.kind.displayName,
          'first': d.span(root)['first']!, 'last': d.span(root)['last']!,
          'signature': seams.signature(d)
        }).toList(), 'edges': rows
      };
    }
    stdout.writeln(jsonEncode({'files': output, 'resolved_edges': resolved}));
  } catch (error) {
    stderr.writeln('symbol map refused: $error');
    exitCode = 2;
  }
}
