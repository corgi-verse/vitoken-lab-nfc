//! Canonical normalization using Unicode 15.0.0 with input code-point provenance.
use std::{borrow::Cow, ops::Range};

use unicode_normalization::{
    char::{canonical_combining_class, decompose_canonical},
    is_nfc_quick, IsNormalized, UnicodeNormalization,
};

pub use unicode_normalization::UNICODE_VERSION;

pub fn normalize(text: &str) -> Cow<'_, str> {
    if is_nfc_quick(text.chars()) == IsNormalized::Yes {
        return Cow::Borrowed(text);
    }
    Cow::Owned(text.nfc().collect())
}

/// For each output code point, half-open input ranges in ascending input order.
pub type Alignment = Vec<Vec<Range<usize>>>;

fn ordered_decomposition(text: &str) -> Vec<(char, usize)> {
    let mut components = Vec::new();
    let mut start = 0;
    for (index, scalar) in text.chars().enumerate() {
        decompose_canonical(scalar, |part| {
            if canonical_combining_class(part) == 0 {
                components[start..].sort_by_key(|&(c, _)| canonical_combining_class(c));
                start = components.len() + 1;
            }
            components.push((part, index));
        });
    }
    components[start..].sort_by_key(|&(c, _)| canonical_combining_class(c));
    components
}

pub fn normalize_aligned(text: &str) -> (Cow<'_, str>, Alignment) {
    let normalized = normalize(text);
    if normalized == text {
        let identity = text.chars().enumerate().map(|(i, _)| vec![i..i + 1]);
        return (normalized, identity.collect());
    }
    // Equal canonical decompositions allow provenance to follow reordering and composition.
    let before = ordered_decomposition(text);
    let after = ordered_decomposition(&normalized);
    debug_assert!(before.iter().map(|x| x.0).eq(after.iter().map(|x| x.0)));
    let mut origins = vec![Vec::new(); normalized.chars().count()];
    for ((_, input), (_, output)) in before.into_iter().zip(after) {
        origins[output].push(input);
    }
    let alignment = origins
        .into_iter()
        .map(|mut indices| {
            indices.sort_unstable();
            indices.dedup();
            let mut ranges: Vec<Range<usize>> = Vec::new();
            for index in indices {
                match ranges.last_mut() {
                    Some(span) if span.end == index => span.end += 1,
                    _ => ranges.push(index..index + 1),
                }
            }
            ranges
        })
        .collect();
    (normalized, alignment)
}

#[cfg(feature = "python")]
mod python {
    use pyo3::prelude::*;

    #[pyfunction]
    fn normalize(text: &str) -> String {
        super::normalize(text).into_owned()
    }

    type PythonAlignment = Vec<Vec<(usize, usize)>>;

    #[pyfunction]
    fn normalize_aligned(text: &str) -> (String, PythonAlignment) {
        let (result, alignment) = super::normalize_aligned(text);
        let locations = alignment
            .into_iter()
            .map(|ranges| {
                ranges
                    .into_iter()
                    .map(|span| (span.start, span.end))
                    .collect()
            })
            .collect();
        (result.into_owned(), locations)
    }

    #[pymodule]
    fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
        module.add("UNICODE_VERSION", super::UNICODE_VERSION)?;
        module.add_function(wrap_pyfunction!(normalize, module)?)?;
        module.add_function(wrap_pyfunction!(normalize_aligned, module)?)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn supports_composition_expansion_reordering_and_noncontiguous_origins() {
        assert!(matches!(normalize("Việt 👩"), Cow::Borrowed(_)));
        assert_eq!(
            normalize_aligned("a\u{0306}\u{0301}"),
            ("ắ".into(), vec![vec![0..3]])
        );
        assert_eq!(
            normalize_aligned("\u{0344}"),
            ("\u{0308}\u{0301}".into(), vec![vec![0..1], vec![0..1]])
        );
        assert_eq!(
            normalize_aligned("👩a\u{0301}\u{0323}"),
            (
                "👩ạ\u{0301}".into(),
                vec![vec![0..1], vec![1..2, 3..4], vec![2..3]]
            )
        );
        assert_eq!(
            normalize_aligned("\u{0315}\u{0300}"),
            ("\u{0300}\u{0315}".into(), vec![vec![1..2], vec![0..1]])
        );
    }
}
