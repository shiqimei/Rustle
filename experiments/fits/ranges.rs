// Safe Rust implementations of the same range check, including deliberate mistakes.
pub fn fits(start: u8, count: u8, limit: u8) -> bool {
    start <= limit && count <= limit - start
}

pub fn strict(start: u8, count: u8, limit: u8) -> bool {
    start <= limit && count < limit - start
}

pub fn naive(start: u8, count: u8, limit: u8) -> bool {
    start + count <= limit
}

// A control for the capture boundary. The probe has no rule for XOR.
#[cfg(probe_control)]
pub fn outside(start: u8, count: u8, limit: u8) -> bool {
    (start ^ count) <= limit
}

// Checking the sum *after* addition works only if this addition wraps.
pub fn postcheck(start: u8, count: u8, limit: u8) -> bool {
    let end = start + count;
    start <= end && end <= limit
}
