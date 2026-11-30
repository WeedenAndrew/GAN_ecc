#[test]
fn passes() {
    assert_eq!(adapter_probe::caller(&[3, 4, 5]), 5);
}
