use std::io::{self, Write};
use std::process::Command;

#[test]
fn duration_replay_cli_is_reproducible() {
    let run = || {
        let output = Command::new("python3").args(["-B", "tests/duration_replay.py"])
            .current_dir(env!("CARGO_MANIFEST_DIR")).output().expect("python3 required");
        assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
        String::from_utf8(output.stdout).unwrap()
    };
    let first = run();
    assert_eq!(first, run());
    assert_eq!(first.lines().filter(|line| line.contains("/384, placed late=")).count(), 6);
    assert_eq!(first.lines().filter(|line| line.contains("finished=")).count(), 18);
    io::stdout().write_all(first.as_bytes()).unwrap();
}
