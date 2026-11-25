import 'package:fixture/amount.dart';
import 'package:fixture/cart.dart';
import 'package:fixture/quote.dart';
import 'package:test/test.dart';

void main() {
  test('cart uses the price', () {
    expect(checkout(const Amount(3)).value, 6);
  });
  test('quote uses the price', () {
    expect(quote(const Amount(4)).value, 8);
  });
}
