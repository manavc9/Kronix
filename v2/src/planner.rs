use crate::domain::{Facility, Stage, Visit, Workspace};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};
const HORIZON: u32 = 60;
#[derive(Clone, Debug, Serialize)]
pub struct Slot { pub visit_id: u64, pub car: String, pub bay: u32, pub start: u32, pub end: u32, pub ship_ready: u32, pub fixed: bool, pub late: bool }
#[derive(Clone, Debug, Serialize)]
pub struct Exception { pub visit_id: u64, pub car: String, pub reason: String }
#[derive(Clone, Debug, Serialize)]
pub struct Plan { pub revision: u64, pub rows: Vec<Slot>, pub exceptions: Vec<Exception>, pub late: usize, pub coverage: usize }
#[derive(Debug, Serialize)]
pub struct Change { pub visit_id: u64, pub car: String, pub baseline_ship: Option<u32>, pub proposed_ship: Option<u32> }
#[derive(Debug, Serialize)]
pub struct Comparison { pub baseline: Plan, pub proposed: Plan, pub changes: Vec<Change>, pub forced_applied: bool }

pub fn schedule(w: &Workspace, f: &Facility, force: Option<u64>) -> Result<Plan,String> {
    let visits: Vec<&Visit> = w.visits.iter().filter(|v| v.facility == f.name && v.stage != Stage::Closed).collect();
    let mut free = vec![0u32; f.bays as usize];
    let mut crew = vec![0u32; HORIZON as usize];
    let mut rows = Vec::new(); let mut exceptions = Vec::new();
    let mut occupied = BTreeSet::new();
    let make = |v: &Visit, bay, start, end, fixed| Slot { visit_id:v.id, car:v.car.clone(), bay, start,end,ship_ready:end+2,fixed,late:v.committed_day.is_some_and(|d| end+2>d) };
    for v in visits.iter().copied().filter(|v| v.stage == Stage::Repair) {
        let bay = v.bay.ok_or("Active repair lacks bay")?;
        if bay == 0 || bay > f.bays || !occupied.insert(bay) || v.repair_days == 0 || v.repair_days > HORIZON { return Err("Invalid actual occupancy".into()); }
        free[(bay-1) as usize] = v.repair_days;
        for d in 0..v.repair_days { crew[d as usize]+=1; }
        rows.push(make(v,bay,0,v.repair_days,true));
    }
    if crew.iter().any(|&c| c>f.crews) { return Err("Actual workload exceeds modeled crew capacity".into()); }
    let mut ready = Vec::new();
    for v in visits.iter().copied().filter(|v| v.stage != Stage::Repair) {
        if v.ready() { ready.push(v); }
        else {
            exceptions.push(Exception { visit_id:v.id, car:v.car.clone(),reason:v.blockers().join("; ") });
        }
    }
    if force.is_some_and(|id| !ready.iter().any(|v| v.id==id)) { return Err("What-if car is not confirmed ready at this facility".into()); }
    ready.sort_by_key(|v| (force!=Some(v.id), v.committed_day.is_none(), v.committed_day.unwrap_or(u32::MAX), std::cmp::Reverse(v.priority), std::cmp::Reverse(v.age_days), v.id));
    for v in ready {
        let mut best: Option<(u32,usize)> = None;
        if v.repair_days>0 && v.repair_days<=HORIZON {
            for (b,&available) in free.iter().enumerate() {
                for s in available..=HORIZON-v.repair_days {
                    if (s..s+v.repair_days).all(|d| crew[d as usize]<f.crews) {
                        let candidate=(s,b);
                        if best.is_none_or(|x| candidate<x) { best=Some(candidate); }
                        break;
                    }
                }
            }
        }
        if let Some((start,b))=best {
            let end=start+v.repair_days;
            free[b]=end;
            for d in start..end { crew[d as usize]+=1; }
            rows.push(make(v,b as u32+1,start,end,false));
        } else { exceptions.push(Exception { visit_id:v.id,car:v.car.clone(),reason:"No feasible slot inside 60-day repair horizon".into() }); }
    }
    rows.sort_by_key(|r|(r.start,r.bay,r.visit_id));
    let late=rows.iter().filter(|r|r.late).count();
    let coverage=rows.len();
    Ok(Plan { revision:w.revision, rows, exceptions,late,coverage })
}
pub fn compare(w:&Workspace, f:&Facility, force:Option<u64>)->Result<Comparison,String>{
    let baseline=schedule(w,f,None)?;
    let proposed=schedule(w,f,force)?;
    let a:BTreeMap<_,_>=baseline.rows.iter().map(|r|(r.visit_id,r.ship_ready)).collect();
    let b:BTreeMap<_,_>=proposed.rows.iter().map(|r|(r.visit_id,r.ship_ready)).collect();
    let changes=w.visits.iter().filter(|v|v.facility==f.name && a.get(&v.id)!=b.get(&v.id)).map(|v|Change{visit_id:v.id,car:v.car.clone(),baseline_ship:a.get(&v.id).copied(),proposed_ship:b.get(&v.id).copied()}).collect();
    let forced_applied=force.is_some_and(|id|proposed.rows.iter().filter(|r|!r.fixed).min_by_key(|r|(r.start,r.bay)).is_some_and(|r|r.visit_id==id));
    Ok(Comparison{baseline,proposed,changes,forced_applied})
}
#[cfg(test)]
mod tests {
    use super::*;
    use crate::domain::demo;
    #[test] fn constraints_and_coverage(){
        let w=demo(); let f=&w.facilities[0];let p=schedule(&w,f,None).unwrap();
        assert_eq!(p.rows.len()+p.exceptions.len(),18);
        assert!(!p.rows.iter().any(|r|r.visit_id==6));
        for a in &p.rows {for b in &p.rows {if a.visit_id!=b.visit_id&&a.bay==b.bay{assert!(a.end<=b.start||b.end<=a.start);}}}
        for d in 0..HORIZON {assert!(p.rows.iter().filter(|r|r.start<=d&&d<r.end).count()<=f.crews as usize);}
        assert_eq!(p.rows.iter().filter(|r|r.fixed).count(),2);
    }
    #[test] fn what_if_no_mutation(){let w=demo();let p=compare(&w,&w.facilities[0],Some(8)).unwrap();assert!(p.forced_applied);assert_eq!(w.revision,0);assert!(compare(&w,&w.facilities[0],Some(6)).is_err());}

    #[test]
    fn priority_cannot_displace_active_work_or_extend_the_horizon() {
        let mut w = demo();
        w.facilities[0].bays = 1;
        w.facilities[0].crews = 1;
        w.visits.retain(|v| matches!(v.id, 1 | 3 | 4));
        for v in &mut w.visits {
            v.repair_days = match v.id { 1 => 58, 3 => 3, 4 => 2, _ => unreachable!() };
        }
        assert!(w.visits.iter().filter(|v| v.id != 1).all(|v| v.ready()));
        let result = compare(&w, &w.facilities[0], Some(3)).unwrap();
        assert!(!result.forced_applied);
        for plan in [&result.baseline, &result.proposed] {
            let slots: Vec<_> = plan.rows.iter()
                .map(|r| (r.visit_id, r.bay, r.start, r.end, r.fixed)).collect();
            assert_eq!(slots, [(1, 1, 0, 58, true), (4, 1, 58, 60, false)]);
            assert_eq!(plan.exceptions.len(), 1);
            assert_eq!(plan.exceptions[0].visit_id, 3);
            assert!(plan.exceptions[0].reason.contains("60-day repair horizon"));
        }
    }
}
