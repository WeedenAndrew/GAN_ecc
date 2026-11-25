import 'package:feature/feature.dart';
import 'package:test/test.dart';

void main() {
  test('empty string gives an empty map', () => expect(countWords(''), isEmpty));
  test('repeats are counted', () => expect(countWords('a a a'), {'a': 3}));
  test('case-insensitive', () => expect(countWords('The the THE'), {'the': 3}));
  test('punctuation is stripped', () =>
      expect(countWords('hello, world! hello.'), {'hello': 2, 'world': 1}));
  test('punctuation alone is not a word', () => expect(countWords('...'), isEmpty));
}
