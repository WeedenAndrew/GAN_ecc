pub mod engine;

pub fn caller(values: &[i32]) -> i32 {
    crate::engine::seed(values)
}
