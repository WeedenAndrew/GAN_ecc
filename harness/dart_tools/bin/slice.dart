// Pinning analyzer keeps source-location identity stable across slice runs.
// ignore_for_file: deprecated_member_use

import 'dart:convert';
import 'dart:io';

import 'package:analyzer/dart/analysis/analysis_context_collection.dart';
import 'package:analyzer/dart/analysis/results.dart';
import 'package:analyzer/dart/ast/ast.dart';
import 'package:analyzer/dart/ast/visitor.dart';
import 'package:analyzer/dart/element/element.dart';
import 'package:path/path.dart' as p;

// Source locations, rather than names, keep same-named methods separate.
String? key(Element? element) {
  if (element == null || element.source == null) return null;
  return '${p.normalize(element.source!.fullName)}:${element.nameOffset}';
}

class Decl {
  final AstNode node;
  final Element element;
  final ResolvedUnitResult unit;
  Decl(this.node, this.element, this.unit);

  String get symbol => element is ConstructorElement
      ? '${element.enclosingElement3!.displayName}.${element.name!.isEmpty ? 'new' : element.name}'
      : element.displayName;

  Map<String, Object> span(String root) => {
        'file': p.relative(unit.path, from: root).replaceAll('\\', '/'),
        'symbol': symbol,
        'first': unit.lineInfo.getLocation(node.offset).lineNumber,
        'last': unit.lineInfo.getLocation(node.end - 1).lineNumber,
      };
}

class Declarations extends GeneralizingAstVisitor<void> {
  final ResolvedUnitResult unit;
  final Map<String, Decl> declarations;
  Declarations(this.unit, this.declarations);

  @override
  void visitNode(AstNode node) {
    if (node is Declaration) {
      final element = node.declaredElement;
      final id = key(element);
      if (id != null && element != null && element is! LocalVariableElement) {
        // A variable's type and modifiers belong to its enclosing declaration.
        AstNode span = node;
        if (node is VariableDeclaration &&
            node.parent is VariableDeclarationList) {
          span = node.parent!.parent!;
        }
        declarations[id] = Decl(span, element, unit);
      }
    }
    super.visitNode(node);
  }
}

class Connections extends GeneralizingAstVisitor<void> {
  final Map<String, Decl> declarations;
  final Map<String, Set<String>> edges;
  String? owner;
  Connections(this.declarations, this.edges);

  void connect(Element? element, {bool callers = false}) {
    var id = key(element);
    // An implicit constructor has no AST declaration; its class does.
    if (!declarations.containsKey(id) && element is ConstructorElement) {
      id = key(element.enclosingElement3);
    }
    if (owner == null || id == owner || !declarations.containsKey(id)) return;
    edges[owner]!.add(id!);
    if (callers) edges[id]!.add(owner!);
  }

  @override
  void visitNode(AstNode node) {
    final previous = owner;
    if (node is Declaration) {
      final id = key(node.declaredElement);
      if (declarations.containsKey(id)) owner = id;
    }
    if (node is SimpleIdentifier && !node.inDeclarationContext()) {
      final element = node.staticElement;
      if (element is ExecutableElement) connect(element, callers: true);
    }
    if (node is ConstructorName) connect(node.staticElement, callers: true);
    if (node is SuperConstructorInvocation)
      connect(node.staticElement, callers: true);
    if (node is RedirectingConstructorInvocation)
      connect(node.staticElement, callers: true);
    if (node is BinaryExpression) connect(node.staticElement, callers: true);
    if (node is PrefixExpression) connect(node.staticElement, callers: true);
    if (node is PostfixExpression) connect(node.staticElement, callers: true);
    if (node is IndexExpression) connect(node.staticElement, callers: true);
    if (node is NamedType) {
      // Only signature types: a local variable type must not expand the slice.
      AstNode? ancestor = node.parent;
      bool body = false;
      while (ancestor != null && ancestor != declarations[owner]?.node) {
        if (ancestor is FunctionBody) body = true;
        ancestor = ancestor.parent;
      }
      if (!body) connect(node.element);
    }
    super.visitNode(node);
    owner = previous;
  }
}

Future<void> main(List<String> args) async {
  try {
    if (args.length != 3 && args.length != 5) {
      throw ArgumentError('slice.dart PROJECT FILE SYMBOL [--rings N]');
    }
    final rings = args.length == 5 && args[3] == '--rings'
        ? int.parse(args[4])
        : (args.length == 3 ? 1 : -1);
    if (rings < 0) throw ArgumentError('rings must be nonnegative');
    final root = p.normalize(p.absolute(args[0]));
    final target = p.normalize(p.join(root, args[1]));
    if (!p.isWithin(root, target)) throw ArgumentError('file outside project');
    final collection = AnalysisContextCollection(includedPaths: [root]);
    final declarations = <String, Decl>{};
    final units = <ResolvedUnitResult>[];
    final files = <String>{};
    for (final context in collection.contexts) {
      files.addAll(context.contextRoot.analyzedFiles().where((f) {
        final parts = p.split(p.relative(f, from: root));
        // Tests must never become builder-visible spans.
        return f.endsWith('.dart') &&
            !parts.any((s) =>
                s == 'test' || s == 'integration_test' || s.startsWith('.')) &&
            !f.endsWith('_test.dart');
      }));
    }
    for (final file in files.toList()..sort()) {
      final result = await collection
          .contextFor(file)
          .currentSession
          .getResolvedUnit(file);
      if (result is! ResolvedUnitResult)
        throw StateError('cannot resolve $file');
      final errors =
          result.errors.where((e) => e.errorCode.errorSeverity.name == 'ERROR');
      if (errors.isNotEmpty)
        throw StateError(
            'cannot slice unresolved source: ${errors.join('; ')}');
      units.add(result);
      result.unit.accept(Declarations(result, declarations));
    }
    final targets = declarations.entries
        .where((e) =>
            p.equals(e.value.unit.path, target) &&
            (e.value.symbol == args[2] ||
                '${e.value.element.enclosingElement3?.displayName}.${e.value.element.displayName}' ==
                    args[2]))
        .toList();
    if (targets.length != 1)
      throw StateError(
          'symbol must resolve once: ${args[1]}:${args[2]} (${targets.length} matches)');
    final edges = {for (final id in declarations.keys) id: <String>{}};
    for (final unit in units) {
      unit.unit.accept(Connections(declarations, edges));
    }
    final selected = {targets.single.key};
    var frontier = selected.toSet();
    for (var ring = 0; ring < rings; ring++) {
      final next = {for (final id in frontier) ...edges[id]!}
        ..removeAll(selected);
      selected.addAll(next);
      frontier = next;
    }
    final spans = selected.map((id) => declarations[id]!.span(root)).toList()
      ..sort((a, b) {
        final file = (a['file'] as String).compareTo(b['file'] as String);
        return file != 0
            ? file
            : (a['first'] as int).compareTo(b['first'] as int);
      });
    stdout.writeln(jsonEncode({
      'declaration': targets.single.value.span(root),
      'spans': spans,
      'rings': rings
    }));
  } catch (error) {
    stderr.writeln('slice refused: $error');
    exitCode = 2;
  }
}
