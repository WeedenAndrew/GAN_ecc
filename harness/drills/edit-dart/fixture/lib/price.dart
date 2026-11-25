import 'amount.dart';

int doubleValue(int value) => value * 2;

Amount price(Amount amount) {
  return Amount(doubleValue(amount.value));
}

int unrelated() => 99;
