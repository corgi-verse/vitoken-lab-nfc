//! Canonical normalization using Unicode 15.0.0 with input code-point provenance,
//! plus opt-in Vietnamese syllable tone-mark placement (`tone-placement-v1`),
//! diacritic stripping (`strip-diacritics-v1`), and chat shorthand normalization (`teencode-v1`).
use std::{borrow::Cow, ops::Range};

use unicode_normalization::{
    char::{canonical_combining_class, decompose_canonical},
    is_nfc_quick, IsNormalized, UnicodeNormalization,
};

pub use unicode_normalization::UNICODE_VERSION;

/// For each output code point, half-open input ranges in ascending input order.
pub type Alignment = Vec<Vec<Range<usize>>>;

/// Normalization profile selector.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Profile {
    /// Strict Unicode 15.0.0 Normalization Form C (`nfc-v1`).
    Nfc,
    /// Unicode 15.0.0 NFC followed by canonical Vietnamese syllable tone placement (`tone-placement-v1`).
    TonePlacementV1,
    /// Unicode 15.0.0 NFC followed by Vietnamese diacritic folding to ASCII base letters (`strip-diacritics-v1`).
    StripDiacriticsV1,
    /// Unicode 15.0.0 NFC + canonical tone placement + unambiguous Vietnamese chat shorthand expansion (`teencode-v1`).
    TeencodeV1,
}

impl Profile {
    pub fn parse(name: &str) -> Option<Self> {
        match name {
            "nfc" | "nfc-v1" => Some(Self::Nfc),
            "tone-placement" | "tone-placement-v1" => Some(Self::TonePlacementV1),
            "strip-diacritics" | "strip-diacritics-v1" => Some(Self::StripDiacriticsV1),
            "teencode" | "teencode-v1" => Some(Self::TeencodeV1),
            _ => None,
        }
    }

    pub const fn canonical_name(self) -> &'static str {
        match self {
            Self::Nfc => "nfc-v1",
            Self::TonePlacementV1 => "tone-placement-v1",
            Self::StripDiacriticsV1 => "strip-diacritics-v1",
            Self::TeencodeV1 => "teencode-v1",
        }
    }
}

pub fn normalize(text: &str) -> Cow<'_, str> {
    if is_nfc_quick(text.chars()) == IsNormalized::Yes {
        return Cow::Borrowed(text);
    }
    Cow::Owned(text.nfc().collect())
}

pub fn normalize_with_profile(text: &str, profile: Profile) -> Cow<'_, str> {
    match profile {
        Profile::Nfc => normalize(text),
        Profile::TonePlacementV1 => {
            let nfc = normalize(text);
            match apply_tone_placement(&nfc) {
                Some(shifted) => Cow::Owned(shifted),
                None => nfc,
            }
        }
        Profile::StripDiacriticsV1 => {
            let nfc = normalize(text);
            match apply_strip_diacritics(&nfc) {
                Some(stripped) => Cow::Owned(stripped),
                None => nfc,
            }
        }
        Profile::TeencodeV1 => {
            let tp = normalize_with_profile(text, Profile::TonePlacementV1);
            match apply_teencode(&tp) {
                Some(expanded) => Cow::Owned(expanded),
                None => tp,
            }
        }
    }
}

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

fn indices_to_ranges(mut indices: Vec<usize>) -> Vec<Range<usize>> {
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
}

fn merge_range_slices(slices: &[Vec<Range<usize>>]) -> Vec<Range<usize>> {
    let mut indices = Vec::new();
    for ranges in slices {
        for r in ranges {
            indices.extend(r.clone());
        }
    }
    indices_to_ranges(indices)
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
    let alignment = origins.into_iter().map(indices_to_ranges).collect();
    (normalized, alignment)
}

pub fn normalize_aligned_with_profile(text: &str, profile: Profile) -> (Cow<'_, str>, Alignment) {
    match profile {
        Profile::Nfc => normalize_aligned(text),
        Profile::TonePlacementV1 => normalize_aligned_tone_placement(text),
        Profile::StripDiacriticsV1 => normalize_aligned_strip_diacritics(text),
        Profile::TeencodeV1 => normalize_aligned_teencode(text),
    }
}

// --- Vietnamese syllable tone-placement engine (`tone-placement-v1`) ---

const VI_VOWEL_TABLE: [[char; 6]; 24] = [
    ['a', 'à', 'ả', 'ã', 'á', 'ạ'],
    ['A', 'À', 'Ả', 'Ã', 'Á', 'Ạ'],
    ['ă', 'ằ', 'ẳ', 'ẵ', 'ắ', 'ặ'],
    ['Ă', 'Ằ', 'Ẳ', 'Ẵ', 'Ắ', 'Ặ'],
    ['â', 'ầ', 'ẩ', 'ẫ', 'ấ', 'ậ'],
    ['Â', 'Ầ', 'Ẩ', 'Ẫ', 'Ấ', 'Ậ'],
    ['e', 'è', 'ẻ', 'ẽ', 'é', 'ẹ'],
    ['E', 'È', 'Ẻ', 'Ẽ', 'É', 'Ẹ'],
    ['ê', 'ề', 'ể', 'ễ', 'ế', 'ệ'],
    ['Ê', 'Ề', 'Ể', 'Ễ', 'Ế', 'Ệ'],
    ['i', 'ì', 'ỉ', 'ĩ', 'í', 'ị'],
    ['I', 'Ì', 'Ỉ', 'Ĩ', 'Í', 'Ị'],
    ['o', 'ò', 'ỏ', 'õ', 'ó', 'ọ'],
    ['O', 'Ò', 'Ỏ', 'Õ', 'Ó', 'Ọ'],
    ['ô', 'ồ', 'ổ', 'ỗ', 'ố', 'ộ'],
    ['Ô', 'Ồ', 'Ổ', 'Ỗ', 'Ố', 'Ộ'],
    ['ơ', 'ờ', 'ở', 'ỡ', 'ớ', 'ợ'],
    ['Ơ', 'Ờ', 'Ở', 'Ỡ', 'Ớ', 'Ợ'],
    ['u', 'ù', 'ủ', 'ũ', 'ú', 'ụ'],
    ['U', 'Ù', 'Ủ', 'Ũ', 'Ú', 'Ụ'],
    ['ư', 'ừ', 'ử', 'ữ', 'ứ', 'ự'],
    ['Ư', 'Ừ', 'Ử', 'Ữ', 'Ứ', 'Ự'],
    ['y', 'ỳ', 'ỷ', 'ỹ', 'ý', 'ỵ'],
    ['Y', 'Ỳ', 'Ỷ', 'Ỹ', 'Ý', 'Ỵ'],
];

const fn is_vi_combining_tone(c: char) -> bool {
    matches!(
        c,
        '\u{0300}' | '\u{0309}' | '\u{0303}' | '\u{0301}' | '\u{0323}'
    )
}

/// Returns `(row_index, tone_index)` in `VI_VOWEL_TABLE`.
fn decompose_vi_vowel(c: char) -> Option<(usize, usize)> {
    for (row_idx, row) in VI_VOWEL_TABLE.iter().enumerate() {
        for (tone_idx, &entry) in row.iter().enumerate() {
            if entry == c {
                return Some((row_idx, tone_idx));
            }
        }
    }
    None
}

const fn row_lower_base(row_idx: usize) -> char {
    VI_VOWEL_TABLE[row_idx & !1][0]
}

const fn row_ascii_base(row_idx: usize) -> char {
    match row_idx {
        0 | 2 | 4 => 'a',
        1 | 3 | 5 => 'A',
        6 | 8 => 'e',
        7 | 9 => 'E',
        10 => 'i',
        11 => 'I',
        12 | 14 | 16 => 'o',
        13 | 15 | 17 => 'O',
        18 | 20 => 'u',
        19 | 21 => 'U',
        22 => 'y',
        23 => 'Y',
        _ => 'a',
    }
}

fn strip_vi_scalar(c: char) -> Option<char> {
    if c == 'đ' {
        return Some('d');
    }
    if c == 'Đ' {
        return Some('D');
    }
    let (row_idx, tone_idx) = decompose_vi_vowel(c)?;
    let ascii = row_ascii_base(row_idx);
    if ascii != c || tone_idx != 0 {
        Some(ascii)
    } else {
        None
    }
}

fn lower_vi_consonant(c: char) -> Option<char> {
    match c {
        'b' | 'c' | 'd' | 'g' | 'h' | 'k' | 'l' | 'm' | 'n' | 'p' | 'q' | 'r' | 's' | 't'
        | 'v' | 'x' | 'đ' => Some(c),
        'B' | 'C' | 'D' | 'G' | 'H' | 'K' | 'L' | 'M' | 'N' | 'P' | 'Q' | 'R' | 'S' | 'T'
        | 'V' | 'X' => Some(c.to_ascii_lowercase()),
        'Đ' => Some('đ'),
        _ => None,
    }
}

fn is_valid_single_onset(c: char) -> bool {
    matches!(
        c,
        'b' | 'c' | 'd' | 'đ' | 'g' | 'h' | 'k' | 'l' | 'm' | 'n' | 'p' | 'r' | 's' | 't' | 'v' | 'x'
    )
}

fn is_valid_coda(coda: &[char]) -> bool {
    matches!(
        coda,
        [] | ['c'] | ['c', 'h'] | ['m'] | ['n'] | ['n', 'g'] | ['n', 'h'] | ['p'] | ['t']
    )
}

/// Returns the canonical tone target offset (`0..nucleus.len()`) within a lowercase base-vowel nucleus.
fn canonical_nucleus_tone_offset(nucleus: &[char], has_coda: bool) -> Option<usize> {
    match (nucleus, has_coda) {
        ([_], _) => Some(0),
        (
            ['a', 'i']
            | ['a', 'o']
            | ['a', 'u']
            | ['a', 'y']
            | ['e', 'o']
            | ['i', 'a']
            | ['i', 'u']
            | ['o', 'a']
            | ['o', 'e']
            | ['o', 'i']
            | ['u', 'a']
            | ['u', 'i']
            | ['u', 'y']
            | ['â', 'u']
            | ['â', 'y']
            | ['ê', 'u']
            | ['ô', 'i']
            | ['ơ', 'i']
            | ['ư', 'a']
            | ['ư', 'i']
            | ['ư', 'u'],
            false,
        ) => Some(0),
        (
            ['u', 'ê']
            | ['u', 'ơ']
            | ['ư', 'ơ']
            | ['i', 'ê']
            | ['y', 'ê']
            | ['u', 'ô']
            | ['u', 'â']
            | ['o', 'ă'],
            false,
        ) => Some(1),
        (
            ['i', 'ê']
            | ['y', 'ê']
            | ['u', 'ô']
            | ['ư', 'ơ']
            | ['u', 'â']
            | ['o', 'ă']
            | ['u', 'ê']
            | ['u', 'ơ']
            | ['o', 'a']
            | ['o', 'e']
            | ['u', 'y']
            | ['o', 'o'],
            true,
        ) => Some(1),
        (
            ['i', 'ê', 'u']
            | ['y', 'ê', 'u']
            | ['u', 'ô', 'i']
            | ['ư', 'ơ', 'i']
            | ['ư', 'ơ', 'u']
            | ['o', 'a', 'i']
            | ['o', 'a', 'y']
            | ['o', 'e', 'o']
            | ['u', 'â', 'y']
            | ['u', 'y', 'a']
            | ['u', 'y', 'u'],
            false,
        ) => Some(1),
        (['u', 'y', 'ê'], true) => Some(2),
        _ => None,
    }
}

/// Inspects a single word slice (already NFC) and returns `Some((src_idx, dst_idx, new_src_char, new_dst_char))`
/// if and only if the word is a valid Vietnamese syllable whose single tone mark is on a non-canonical vowel.
fn find_tone_shift(word: &[char]) -> Option<(usize, usize, char, char)> {
    let n = word.len();
    if n < 2 || n > 8 {
        return None;
    }
    let mut lower_bases = [char::default(); 8];
    let mut vowel_rows = [None; 8];
    let mut tones = [0usize; 8];
    let mut tone_count = 0usize;
    let mut src_pos = 0usize;

    for (i, &ch) in word.iter().enumerate() {
        if let Some((row_idx, tone_idx)) = decompose_vi_vowel(ch) {
            lower_bases[i] = row_lower_base(row_idx);
            vowel_rows[i] = Some(row_idx);
            tones[i] = tone_idx;
            if tone_idx != 0 {
                tone_count += 1;
                src_pos = i;
            }
        } else if let Some(c) = lower_vi_consonant(ch) {
            lower_bases[i] = c;
        } else {
            return None;
        }
    }

    if tone_count != 1 {
        return None;
    }

    let onset_len = if n >= 3 && lower_bases[0..3] == ['n', 'g', 'h'] {
        3
    } else if n >= 2 && (lower_bases[0..2] == ['q', 'u'] || lower_bases[0..2] == ['g', 'i']) {
        if n >= 3 && vowel_rows[2].is_some() {
            2
        } else if lower_bases[0] == 'g' {
            1
        } else {
            return None;
        }
    } else if n >= 2
        && matches!(
            &lower_bases[0..2],
            ['c', 'h']
                | ['g', 'h']
                | ['k', 'h']
                | ['n', 'g']
                | ['n', 'h']
                | ['p', 'h']
                | ['t', 'h']
                | ['t', 'r']
        )
    {
        2
    } else if vowel_rows[0].is_none() && is_valid_single_onset(lower_bases[0]) {
        1
    } else if vowel_rows[0].is_some() {
        0
    } else {
        return None;
    };

    let v_start = onset_len;
    let mut v_end = v_start;
    while v_end < n && vowel_rows[v_end].is_some() {
        v_end += 1;
    }
    let nuc_len = v_end - v_start;
    if nuc_len == 0 || nuc_len > 3 {
        return None;
    }
    for i in v_end..n {
        if vowel_rows[i].is_some() {
            return None;
        }
    }
    let coda = &lower_bases[v_end..n];
    if !is_valid_coda(coda) {
        return None;
    }

    if src_pos < v_start.saturating_sub(1) || src_pos >= v_end {
        return None;
    }

    let rel_target = canonical_nucleus_tone_offset(&lower_bases[v_start..v_end], !coda.is_empty())?;
    let dst_pos = v_start + rel_target;
    if dst_pos == src_pos {
        return None;
    }

    let tone_val = tones[src_pos];
    let src_row = vowel_rows[src_pos]?;
    let dst_row = vowel_rows[dst_pos]?;
    let new_src_char = VI_VOWEL_TABLE[src_row][0];
    let new_dst_char = VI_VOWEL_TABLE[dst_row][tone_val];
    Some((src_pos, dst_pos, new_src_char, new_dst_char))
}

fn is_word_char(c: char) -> bool {
    c.is_alphabetic() || canonical_combining_class(c) != 0
}

fn apply_tone_placement(nfc_text: &str) -> Option<String> {
    let mut chars: Vec<char> = nfc_text.chars().collect();
    let n = chars.len();
    let mut changed = false;
    let mut i = 0;
    while i < n {
        if !is_word_char(chars[i]) {
            i += 1;
            continue;
        }
        let start = i;
        while i < n && is_word_char(chars[i]) {
            i += 1;
        }
        if let Some((rel_src, rel_dst, new_src, new_dst)) = find_tone_shift(&chars[start..i]) {
            chars[start + rel_src] = new_src;
            chars[start + rel_dst] = new_dst;
            changed = true;
        }
    }
    if changed {
        Some(chars.into_iter().collect())
    } else {
        None
    }
}

fn normalize_aligned_tone_placement(text: &str) -> (Cow<'_, str>, Alignment) {
    let nfc_cow = normalize(text);
    let mut nfc_chars: Vec<char> = nfc_cow.chars().collect();
    let m = nfc_chars.len();
    let mut base_origins: Vec<Vec<usize>> = vec![Vec::new(); m];
    let mut tone_origins: Vec<Vec<usize>> = vec![Vec::new(); m];

    if nfc_cow == text {
        for (i, &ch) in nfc_chars.iter().enumerate() {
            base_origins[i].push(i);
            if decompose_vi_vowel(ch).is_some_and(|(_, t)| t != 0) {
                tone_origins[i].push(i);
            }
        }
    } else {
        let before = ordered_decomposition(text);
        let after = ordered_decomposition(&nfc_cow);
        debug_assert!(before.iter().map(|x| x.0).eq(after.iter().map(|x| x.0)));
        for ((part, input_idx), (_, output_idx)) in before.into_iter().zip(after) {
            if is_vi_combining_tone(part)
                && decompose_vi_vowel(nfc_chars[output_idx]).is_some_and(|(_, t)| t != 0)
            {
                tone_origins[output_idx].push(input_idx);
            } else {
                base_origins[output_idx].push(input_idx);
            }
        }
        for i in 0..m {
            if base_origins[i].is_empty() && !tone_origins[i].is_empty() {
                base_origins[i] = tone_origins[i].clone();
            }
        }
    }

    let mut shifted = false;
    let mut i = 0;
    while i < m {
        if !is_word_char(nfc_chars[i]) {
            i += 1;
            continue;
        }
        let start = i;
        while i < m && is_word_char(nfc_chars[i]) {
            i += 1;
        }
        if let Some((rel_src, rel_dst, new_src, new_dst)) = find_tone_shift(&nfc_chars[start..i]) {
            let src = start + rel_src;
            let dst = start + rel_dst;
            nfc_chars[src] = new_src;
            nfc_chars[dst] = new_dst;
            let moved_tone = std::mem::take(&mut tone_origins[src]);
            tone_origins[dst].extend(moved_tone);
            shifted = true;
        }
    }

    if !shifted && nfc_cow == text {
        let identity = (0..m).map(|idx| vec![idx..idx + 1]).collect();
        return (nfc_cow, identity);
    }

    let alignment: Alignment = base_origins
        .into_iter()
        .zip(tone_origins)
        .map(|(mut base, tone)| {
            base.extend(tone);
            indices_to_ranges(base)
        })
        .collect();

    let out_cow = if shifted {
        Cow::Owned(nfc_chars.into_iter().collect())
    } else {
        nfc_cow
    };
    (out_cow, alignment)
}

// --- Vietnamese diacritic stripping engine (`strip-diacritics-v1`) ---

fn apply_strip_diacritics(nfc_text: &str) -> Option<String> {
    let mut chars: Vec<char> = nfc_text.chars().collect();
    let n = chars.len();
    let mut changed = false;
    for i in 0..n {
        // Skip stripping a base character if followed by an uncomposed combining mark
        // so that arbitrary stacked Unicode combining sequences stay idempotent under NFC.
        if i + 1 < n && canonical_combining_class(chars[i + 1]) != 0 {
            continue;
        }
        if let Some(ascii) = strip_vi_scalar(chars[i]) {
            chars[i] = ascii;
            changed = true;
        }
    }
    if changed {
        Some(chars.into_iter().collect())
    } else {
        None
    }
}

fn normalize_aligned_strip_diacritics(text: &str) -> (Cow<'_, str>, Alignment) {
    let (nfc_cow, alignment) = normalize_aligned(text);
    match apply_strip_diacritics(&nfc_cow) {
        Some(stripped) => (Cow::Owned(stripped), alignment),
        None => (nfc_cow, alignment),
    }
}

// --- Vietnamese chat shorthand / teencode engine (`teencode-v1`) ---

fn lookup_teencode_lower(word_lower: &str) -> Option<&'static str> {
    match word_lower {
        "ko" | "k" | "hok" | "khum" | "hem" => Some("không"),
        "đc" | "dc" => Some("được"),
        "vs" => Some("với"),
        "trc" => Some("trước"),
        "ng" => Some("người"),
        "ngta" => Some("người ta"),
        "mk" | "mik" => Some("mình"),
        "bn" => Some("bạn"),
        "mn" | "mng" => Some("mọi người"),
        "ntn" => Some("như thế nào"),
        "bh" | "bgio" => Some("bây giờ"),
        "cx" => Some("cũng"),
        "r" | "rùi" => Some("rồi"),
        "j" | "zì" => Some("gì"),
        "đag" | "dag" => Some("đang"),
        "bt" | "bít" => Some("biết"),
        "ib" => Some("nhắn tin"),
        "sp" => Some("sản phẩm"),
        "nv" => Some("nhân viên"),
        "tp" => Some("thành phố"),
        "tphcm" => Some("thành phố Hồ Chí Minh"),
        "hn" => Some("Hà Nội"),
        "vn" => Some("Việt Nam"),
        "lun" => Some("luôn"),
        "iu" => Some("yêu"),
        "uk" | "ukm" => Some("ừ"),
        "ik" => Some("đi"),
        "z" | "zậy" => Some("vậy"),
        "e" => Some("em"),
        _ => None,
    }
}

fn is_url_or_id_boundary_before(chars: &[char], start: usize) -> bool {
    if start == 0 {
        return false;
    }
    matches!(
        chars[start - 1],
        '/' | ':' | '.' | '@' | '_' | '-' | '#' | '?' | '=' | '&' | '+' | '~'
    )
}

fn is_url_or_id_boundary_after(chars: &[char], end: usize) -> bool {
    let n = chars.len();
    if end >= n {
        return false;
    }
    match chars[end] {
        '/' | ':' | '@' | '_' | '-' | '=' | '&' => true,
        '.' => end + 1 < n && (chars[end + 1].is_alphanumeric() || is_word_char(chars[end + 1])),
        _ => false,
    }
}

fn expand_teencode_token(word: &[char]) -> Option<Vec<char>> {
    if word.is_empty() || word.len() > 6 {
        return None;
    }
    if word.iter().any(|&c| canonical_combining_class(c) != 0) {
        return None;
    }
    let lower: String = word.iter().flat_map(|c| c.to_lowercase()).collect();
    let replacement = lookup_teencode_lower(&lower)?;
    let mut rep_chars: Vec<char> = replacement.chars().collect();
    if word[0].is_uppercase() {
        if let Some(first) = rep_chars.first_mut() {
            if let Some(up) = first.to_uppercase().next() {
                *first = up;
            }
        }
    }
    Some(rep_chars)
}

fn apply_teencode(tp_text: &str) -> Option<String> {
    let chars: Vec<char> = tp_text.chars().collect();
    let n = chars.len();
    let mut out: Vec<char> = Vec::with_capacity(n);
    let mut changed = false;
    let mut i = 0;
    while i < n {
        if !is_word_char(chars[i]) {
            out.push(chars[i]);
            i += 1;
            continue;
        }
        let start = i;
        while i < n && is_word_char(chars[i]) {
            i += 1;
        }
        if !is_url_or_id_boundary_before(&chars, start)
            && !is_url_or_id_boundary_after(&chars, i)
        {
            if let Some(rep) = expand_teencode_token(&chars[start..i]) {
                out.extend(rep);
                changed = true;
                continue;
            }
        }
        out.extend_from_slice(&chars[start..i]);
    }
    if changed {
        Some(out.into_iter().collect())
    } else {
        None
    }
}

fn normalize_aligned_teencode(text: &str) -> (Cow<'_, str>, Alignment) {
    let (tp_cow, tp_align) = normalize_aligned_tone_placement(text);
    let chars: Vec<char> = tp_cow.chars().collect();
    let n = chars.len();
    let mut out_chars: Vec<char> = Vec::with_capacity(n);
    let mut out_align: Alignment = Vec::with_capacity(n);
    let mut changed = false;
    let mut i = 0;
    while i < n {
        if !is_word_char(chars[i]) {
            out_chars.push(chars[i]);
            out_align.push(tp_align[i].clone());
            i += 1;
            continue;
        }
        let start = i;
        while i < n && is_word_char(chars[i]) {
            i += 1;
        }
        if !is_url_or_id_boundary_before(&chars, start)
            && !is_url_or_id_boundary_after(&chars, i)
        {
            if let Some(rep) = expand_teencode_token(&chars[start..i]) {
                let merged_span = merge_range_slices(&tp_align[start..i]);
                for ch in rep {
                    out_chars.push(ch);
                    out_align.push(merged_span.clone());
                }
                changed = true;
                continue;
            }
        }
        for idx in start..i {
            out_chars.push(chars[idx]);
            out_align.push(tp_align[idx].clone());
        }
    }
    if !changed {
        return (tp_cow, tp_align);
    }
    (Cow::Owned(out_chars.into_iter().collect()), out_align)
}

#[cfg(feature = "python")]
mod python {
    use pyo3::{exceptions::PyValueError, prelude::*};

    use super::Profile;

    fn parse_profile(profile: &str) -> PyResult<Profile> {
        Profile::parse(profile).ok_or_else(|| {
            PyValueError::new_err(format!("unsupported normalization profile: '{profile}'"))
        })
    }

    #[pyfunction]
    #[pyo3(signature = (text, profile = "nfc"))]
    fn normalize(text: &str, profile: &str) -> PyResult<String> {
        let parsed = parse_profile(profile)?;
        Ok(super::normalize_with_profile(text, parsed).into_owned())
    }

    type PythonAlignment = Vec<Vec<(usize, usize)>>;

    #[pyfunction]
    #[pyo3(signature = (text, profile = "nfc"))]
    fn normalize_aligned(text: &str, profile: &str) -> PyResult<(String, PythonAlignment)> {
        let parsed = parse_profile(profile)?;
        let (result, alignment) = super::normalize_aligned_with_profile(text, parsed);
        let locations = alignment
            .into_iter()
            .map(|ranges| {
                ranges
                    .into_iter()
                    .map(|span| (span.start, span.end))
                    .collect()
            })
            .collect();
        Ok((result.into_owned(), locations))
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

    #[test]
    fn supports_vietnamese_tone_placement_and_provenance() {
        assert!(matches!(
            normalize_with_profile("hòa bình", Profile::TonePlacementV1),
            Cow::Borrowed(_)
        ));
        assert_eq!(
            normalize_aligned_with_profile("hoà", Profile::TonePlacementV1),
            ("hòa".into(), vec![vec![0..1], vec![1..3], vec![2..3]])
        );
        assert_eq!(
            normalize_aligned_with_profile("hoa\u{0300}", Profile::TonePlacementV1),
            (
                "hòa".into(),
                vec![vec![0..1], vec![1..2, 3..4], vec![2..3]]
            )
        );
        assert_eq!(
            normalize_aligned_with_profile("trư\u{0300}ơng", Profile::TonePlacementV1),
            (
                "trường".into(),
                vec![
                    vec![0..1],
                    vec![1..2],
                    vec![2..3],
                    vec![3..5],
                    vec![5..6],
                    vec![6..7]
                ]
            )
        );
        assert_eq!(
            normalize_with_profile(
                "hoà bình, văn hoá, sức khoẻ, phong thuỷ, qúy khách, trừơng học",
                Profile::TonePlacementV1
            ),
            "hòa bình, văn hóa, sức khỏe, phong thủy, quý khách, trường học"
        );
    }

    #[test]
    fn supports_strip_diacritics_and_teencode_profiles() {
        assert_eq!(
            normalize_aligned_with_profile("Đa\u{0306}\u{0301}k Lă\u{0301}k", Profile::StripDiacriticsV1),
            (
                "Dak Lak".into(),
                vec![
                    vec![0..1],
                    vec![1..4],
                    vec![4..5],
                    vec![5..6],
                    vec![6..7],
                    vec![7..9],
                    vec![9..10],
                ]
            )
        );
        assert_eq!(
            normalize_with_profile("ok, mai e qua nha, ko đc trễ!", Profile::TeencodeV1),
            "ok, mai em qua nha, không được trễ!"
        );
        assert_eq!(
            normalize_aligned_with_profile("ko", Profile::TeencodeV1),
            (
                "không".into(),
                vec![vec![0..2], vec![0..2], vec![0..2], vec![0..2], vec![0..2]]
            )
        );
        assert_eq!(
            normalize_with_profile("https://ko.example.vn/dc?k=1", Profile::TeencodeV1),
            "https://ko.example.vn/dc?k=1"
        );
    }
}
