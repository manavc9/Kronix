//! Read-only synthetic materials hold. The existing gate has no release date.
use crate::domain::{Gate, Workspace};
use crate::planner::{schedule, Plan, Slot};
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Serialize)]
pub struct MaterialsHold {
    scenario: &'static str,
    facility: String,
    held_visit_id: u64,
    pub baseline: Plan,
    pub hypothetical: Plan,
    changes: Vec<PlacementChange>,
}

#[derive(Serialize)]
struct PlacementChange {
    visit_id: u64,
    before: Option<Placement>,
    after: Option<Placement>,
}

#[derive(PartialEq, Eq, Serialize)]
struct Placement {
    bay: u32,
    start: u32,
    end: u32,
}

fn placements(plan: &Plan) -> BTreeMap<u64, Placement> {
    plan.rows.iter().map(|Slot { visit_id, bay, start, end, .. }| {
        (*visit_id, Placement { bay: *bay, start: *start, end: *end })
    }).collect()
}

pub fn materials_hold(mut snapshot: Workspace, facility: &str, visit_id: u64) -> Result<MaterialsHold, String> {
    let f = snapshot.facilities.iter().find(|f| f.name == facility)
        .ok_or("Unknown facility")?.clone();
    let index = snapshot.visits.iter().position(|v| v.id == visit_id && v.facility == facility)
        .ok_or("Unknown visit at this facility")?;
    if !snapshot.visits[index].ready() {
        return Err("Materials hold requires a confirmed-ready visit".into());
    }

    let baseline = schedule(&snapshot, &f, None)?;
    snapshot.visits[index].materials = Gate::Pending;
    let hypothetical = schedule(&snapshot, &f, None)?;

    let changes = placement_changes(&baseline, &hypothetical);
    Ok(MaterialsHold {
        scenario: "hypothetical_materials_hold", facility: f.name, held_visit_id: visit_id,
        baseline, hypothetical, changes,
    })
}

fn placement_changes(baseline: &Plan, hypothetical: &Plan) -> Vec<PlacementChange> {
    let mut before = placements(baseline);
    let mut after = placements(hypothetical);
    let ids: BTreeSet<_> = before.keys().chain(after.keys()).copied().collect();
    ids.into_iter().filter_map(|visit_id| {
        let before = before.remove(&visit_id);
        let after = after.remove(&visit_id);
        (before != after).then_some(PlacementChange { visit_id, before, after })
    }).collect()
}

#[derive(Serialize)]
pub struct CrewReduction {
    facility: String,
    baseline_crews: u32,
    hypothetical_crews: u32,
    baseline: Plan,
    hypothetical: Plan,
    changes: Vec<PlacementChange>,
}

pub fn one_fewer_crew(snapshot: &Workspace, facility: &str) -> Result<CrewReduction, String> {
    let current = snapshot.facilities.iter().find(|f| f.name == facility)
        .ok_or("Unknown facility")?;
    let mut reduced = current.clone();
    reduced.crews = current.crews.checked_sub(1).ok_or("Facility already has zero crews")?;
    let baseline = schedule(snapshot, current, None)?;
    let hypothetical = schedule(snapshot, &reduced, None)?;
    let changes = placement_changes(&baseline, &hypothetical);
    Ok(CrewReduction {
        facility: current.name.clone(), baseline_crews: current.crews,
        hypothetical_crews: reduced.crews, baseline, hypothetical, changes,
    })
}

#[cfg(test)]
mod capacity_tests {
    use super::*;

    #[test]
    fn reduction_cannot_displace_active_work() {
        let mut snapshot = crate::domain::demo();
        snapshot.facilities[0].crews = 2;
        assert!(matches!(one_fewer_crew(&snapshot, "Thornfield"), Err(e) if e.contains("Actual workload")));
    }
}
