use feature::count_words;
use std::collections::HashMap;

#[test]
fn empty_string_gives_an_empty_map() {
    assert!(count_words("").is_empty(), "empty strings give empty maps");
}

#[test]
fn repeats_are_counted() {
    assert_eq!(count_words("a a a"), HashMap::from([("a".into(), 3)]), "repeated words are counted");
}

#[test]
fn case_insensitive() {
    assert_eq!(count_words("The the THE"), HashMap::from([("the".into(), 3)]), "word counts ignore case");
}

#[test]
fn punctuation_is_stripped() {
    assert_eq!(
        count_words("hello, world! hello."),
        HashMap::from([("hello".into(), 2), ("world".into(), 1)]),
        "punctuation is stripped from word boundaries"
    );
}

#[test]
fn punctuation_alone_is_skipped() {
    assert!(count_words("...").is_empty(), "punctuation alone is skipped");
}
