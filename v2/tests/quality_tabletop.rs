//! KRX-035 fictional acceptance examples. These are expected snapshots, not command handlers.
//! Each sequence starts with one visit in Quality, version 0, no bay and no evidence.
//! Shop/CSR/Scheduler are illustrative labels only. No application or database is opened.

struct Step {
    event: &'static str,
    role: &'static str,
    seen: u8,
    outcome: &'static str,
    version: u8,
    stage: &'static str,
    clearance: &'static str,
    evidence: &'static [&'static str],
    links: &'static [&'static str],
}

macro_rules! row {
    ($event:expr,$role:expr,$seen:expr,$out:expr,$version:expr,$stage:expr,$gate:expr,$ids:expr,$links:expr) => {
        Step { event: $event, role: $role, seen: $seen, outcome: $out, version: $version,
               stage: $stage, clearance: $gate, evidence: $ids, links: $links }
    };
}

const REPAIR: &[Step] = &[
    row!("advance pending","shop",0,"reject",0,"Quality","pending",&[],&[]),
    row!("inspection fail","shop",0,"accept",1,"Quality","failed",&["F1"],&[]),
    row!("advance failed","shop",1,"reject",1,"Quality","failed",&["F1"],&[]),
    row!("rework complete","shop",1,"accept",2,"Quality","reinspect",&["F1","W1"],&["F1"]),
    row!("advance without pass","shop",2,"reject",2,"Quality","reinspect",&["F1","W1"],&[]),
    row!("stale pass","shop",1,"reject",2,"Quality","reinspect",&["F1","W1"],&["F1","W1"]),
    row!("wrong-role pass","scheduler",2,"reject",2,"Quality","reinspect",&["F1","W1"],&["F1","W1"]),
    row!("fresh pass","shop",2,"accept",3,"Quality","clear",&["F1","W1","P1"],&["F1","W1"]),
];

const CONFLICT: &[Step] = &[
    row!("initial pass","shop",0,"accept",1,"Quality","clear",&["P2"],&[]),
    row!("advance","shop",1,"accept",2,"Disposition","clear",&["P2"],&["P2"]),
    row!("conflicting fail 09:05","shop",2,"accept",3,"Disposition","conflict",&["P2","F2"],&["P2"]),
    row!("later observation pass 09:10","shop",3,"accept",4,"Disposition","conflict",&["P2","F2","P3"],&["F2"]),
    row!("close with conflict","csr",4,"reject",4,"Disposition","conflict",&["P2","F2","P3"],&[]),
    row!("record resolution","shop",4,"accept",5,"Disposition","reinspect",&["P2","F2","P3","R2"],&["P2","F2","P3"]),
    row!("close on resolution alone","csr",5,"reject",5,"Disposition","reinspect",&["P2","F2","P3","R2"],&[]),
    row!("fresh pass after resolution","shop",5,"accept",6,"Disposition","clear",&["P2","F2","P3","R2","P4"],&["F2","R2"]),
    row!("close after fresh pass","csr",6,"accept",7,"Closed","clear",&["P2","F2","P3","R2","P4"],&["P4"]),
];

#[test]
fn fictional_quality_sequences_have_consistent_expected_snapshots() {
    for sequence in [REPAIR, CONFLICT] {
        let mut prior = (0, "Quality", "pending", &[][..]);
        for step in sequence {
            assert!(["shop", "csr", "scheduler"].contains(&step.role));
            assert!(step.links.iter().all(|id| prior.3.contains(id)), "{}", step.event);
            let next = (step.version, step.stage, step.clearance, step.evidence);
            match step.outcome {
                "reject" => assert_eq!(prior, next, "{}", step.event),
                "accept" => {
                    assert_eq!(step.seen, prior.0);
                    assert_eq!(step.version, prior.0 + 1);
                    assert!(step.evidence.starts_with(prior.3));
                    if step.stage != prior.1 {
                        assert_eq!((prior.2, step.clearance), ("clear", "clear"));
                    }
                }
                _ => panic!("missing event disposition: {}", step.event),
            }
            prior = next;
        }
    }
    assert!(REPAIR[5].seen < REPAIR[5].version);
    assert_eq!((REPAIR[6].role, REPAIR[6].outcome), ("scheduler", "reject"));
    assert_eq!(CONFLICT[3].clearance, "conflict");
    assert_eq!((CONFLICT[4].stage, CONFLICT[4].outcome), ("Disposition", "reject"));
    assert_eq!(CONFLICT[5].links, &["P2", "F2", "P3"]);
    assert_eq!(CONFLICT[6].outcome, "reject");
    assert_eq!(CONFLICT[7].links, &["F2", "R2"]);
    assert_eq!(CONFLICT.last().unwrap().stage, "Closed");
}
