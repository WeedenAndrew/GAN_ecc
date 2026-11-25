import 'amount.dart';
import 'price.dart';

Amount cartTotal(Amount amount) => price(amount);

Amount checkout(Amount amount) => cartTotal(amount);
