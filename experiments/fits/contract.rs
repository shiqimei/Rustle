#![feature(contracts)]
#![allow(incomplete_features)]

#[allow(dead_code)]
mod ranges;

#[core::contracts::ensures(move |r: &bool| *r == (u16::from(start) + u16::from(count) <= u16::from(limit)))]
fn with_contract(start: u8, count: u8, limit: u8) -> bool {
    ranges::strict(start, count, limit)
}

fn main() {
    println!("{}", with_contract(0, 1, 1));
}
