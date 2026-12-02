use std::collections::HashMap;

// Deliberately leaves case unchanged so the stub exercises a behaviour failure.
pub fn count_words(text: &str) -> HashMap<String, usize> {
    let mut counts = HashMap::new();
    for raw in text.split_whitespace() {
        let word = raw.trim_matches(|ch| ".,!?;:\"'()".contains(ch));
        if !word.is_empty() {
            *counts.entry(word.to_owned()).or_default() += 1;
        }
    }
    counts
}
