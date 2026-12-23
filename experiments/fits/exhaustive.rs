mod ranges;

fn main() {
    // The checker uses a wider sum, independently of the MIR translation.
    let mut strict_errors = 0u32;
    let mut naive_errors = 0u32;
    for start in 0..=u8::MAX {
        for count in 0..=u8::MAX {
            let sum = u16::from(start) + u16::from(count);
            for limit in 0..=u8::MAX {
                let expected = sum <= u16::from(limit);
                assert_eq!(ranges::fits(start, count, limit), expected);
                strict_errors += u32::from(ranges::strict(start, count, limit) != expected);
                if cfg!(wrapping_run) || sum <= 255 {
                    naive_errors += u32::from(ranges::naive(start, count, limit) != expected);
                    assert_eq!(ranges::postcheck(start, count, limit), expected);
                }
            }
        }
    }
    assert_eq!(strict_errors, 32_896);
    println!("16,777,216 triples: fits=0 wrong, strict={strict_errors} wrong");
    #[cfg(wrapping_run)]
    {
        assert!(ranges::naive(250, 10, 8));
        assert_eq!(naive_errors, 5_592_320);
        println!("naive={naive_errors} wrong, postcheck=0 wrong (wrapping)");
    }
    #[cfg(not(wrapping_run))]
    {
        assert_eq!(naive_errors, 0);
        // Exercise one overflowing input without unwinding millions of panics.
        let hook = std::panic::take_hook();
        std::panic::set_hook(Box::new(|_| {}));
        let naive = std::panic::catch_unwind(|| ranges::naive(250, 10, 8));
        let postcheck = std::panic::catch_unwind(|| ranges::postcheck(250, 10, 8));
        std::panic::set_hook(hook);
        assert!(naive.is_err() && postcheck.is_err());
        println!("naive and postcheck: correct on non-overflowing inputs, panic on (250, 10, 8)");
    }
}
