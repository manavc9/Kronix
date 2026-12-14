use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Stage { Intake, Inspection, Estimate, AwaitingApproval, Cleaning, Ready, Repair, Quality, Disposition, Closed }
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Gate { Unknown, Pending, Confirmed }
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Inspection {
    pub evidence: String,
    pub prior: Option<String>,
    pub result: String,
    pub clearance: String,
    pub visit_version: u64,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct InspectionInput { evidence: String, prior: Option<String> }

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Visit {
    pub id: u64, pub car: String, pub facility: String, pub customer: String,
    pub stage: Stage, pub approval: Gate, pub materials: Gate,
    pub repair_days: u32, pub priority: u32, pub age_days: u32,
    pub committed_day: Option<u32>, pub bay: Option<u32>, pub note: String,
    pub version: u64,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub inspections: Vec<Inspection>,
}
impl Visit {
    fn quality_clear(&self) -> bool {
        self.inspections.last().is_some_and(|entry| entry.clearance == "clear")
    }

    fn record_inspection(&mut self, result: &str, value: &str) -> Result<(), String> {
        let input: InspectionInput = serde_json::from_str(value).map_err(|_| "Invalid inspection evidence")?;
        let id = &input.evidence;
        if id.is_empty() || id.len() > 64 || !id.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b)) {
            return Err("Use a fictional evidence ID of 1–64 letters, digits, dashes or underscores".into());
        }
        if self.inspections.iter().any(|e| e.evidence == *id) {
            return Err("Evidence ID already recorded on this visit".into());
        }
        let last = self.inspections.last();
        if input.prior.as_deref() != last.map(|e| e.evidence.as_str()) {
            return Err("Review and link the latest inspection entry".into());
        }
        let gate = last.map_or("pending", |e| e.clearance.as_str());
        let clearance = match (result, gate) {
            ("inspect_pass", "pending" | "reinspect" | "clear") => "clear",
            ("inspect_pass", _) | ("inspect_fail", "clear" | "disputed") | ("inspect_dispute", _) => "disputed",
            ("inspect_fail", _) => "failed",
            ("inspect_resolve", "failed" | "disputed") => "reinspect",
            _ => return Err("Resolution requires a failed or disputed inspection".into()),
        };
        self.inspections.push(Inspection { evidence: input.evidence, prior: input.prior,
            result: result.into(), clearance: clearance.into(), visit_version: self.version + 1 });
        Ok(())
    }

    pub fn ready(&self) -> bool {
        self.stage == Stage::Ready && self.approval == Gate::Confirmed
            && self.materials == Gate::Confirmed
    }
    pub fn blockers(&self) -> Vec<&'static str> {
        match self.stage {
            Stage::Quality => return vec!["Post-repair quality stage; repair bay released"],
            Stage::Disposition => return vec!["Post-repair disposition; outbound movement unverified"],
            Stage::Closed => return Vec::new(),
            _ => {}
        }
        let mut v = Vec::new();
        if self.approval != Gate::Confirmed { v.push("Customer approval unconfirmed"); }
        if self.materials != Gate::Confirmed { v.push("Materials unconfirmed"); }
        if !matches!(self.stage, Stage::Ready | Stage::Repair) { v.push("Pre-repair workflow incomplete"); }
        v
    }
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Facility { pub name: String, pub bays: u32, pub crews: u32 }
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Audit { pub revision: u64, pub visit_id: u64, pub role: String, pub action: String, pub at: String }
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Workspace {
    pub revision: u64, pub anchor: String, pub facilities: Vec<Facility>,
    pub visits: Vec<Visit>, pub audit: Vec<Audit>,
}
#[derive(Debug, Deserialize)]
pub struct Command {
    pub visit_id: u64, pub expected_version: u64, pub role: String,
    pub action: String, pub value: Option<String>,
}
#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct DemoIntake {
    pub expected_revision: u64,
    pub role: String,
    pub facility: String,
    pub car: String,
    pub repair_days: u32,
}
impl Workspace {
    pub fn intake(&mut self, request: DemoIntake) -> Result<(), String> {
        if request.role != "csr" { return Err("Customer service demo role required".into()); }
        if request.expected_revision != self.revision { return Err("Stale workspace; review the board before retrying".into()); }
        if !self.facilities.iter().any(|f| f.name == request.facility) { return Err("Unknown facility".into()); }
        let canonical = request.car.strip_prefix("DEMO ").is_some_and(|digits|
            digits.len() == 6 && digits.bytes().all(|c| c.is_ascii_digit()));
        if !canonical { return Err("Use DEMO followed by a space and six ASCII digits".into()); }
        if !(1..=60).contains(&request.repair_days) { return Err("Modeled repair days must be 1–60".into()); }
        if self.visits.iter().any(|v| v.car == request.car && v.stage != Stage::Closed) {
            return Err("This car already has an open visit".into());
        }
        let mut ids = std::collections::BTreeSet::new();
        for v in &self.visits {
            if !ids.insert(v.id) { return Err("Duplicate visit IDs in workspace".into()); }
        }
        let id = ids.last().copied().unwrap_or(0).checked_add(1).ok_or("Visit IDs exhausted")?;
        let revision = self.revision.checked_add(1).ok_or("Workspace revisions exhausted")?;
        self.visits.push(Visit {
            id, car: request.car, facility: request.facility, customer: "Demo customer".into(),
            stage: Stage::Intake, approval: Gate::Unknown, materials: Gate::Unknown,
            repair_days: request.repair_days, priority: 0, age_days: 0, committed_day: None,
            bay: None, note: String::new(), version: 0, inspections: Vec::new(),
        });
        self.revision = revision;
        self.audit.push(Audit { revision, visit_id: id, role: request.role,
            action: "intake".into(), at: chrono::Utc::now().to_rfc3339() });
        Ok(())
    }
    pub fn apply(&mut self, c: Command) -> Result<(), String> {
        let i = self.visits.iter().position(|v| v.id == c.visit_id).ok_or("Unknown visit")?;
        let mut next = self.visits[i].clone();
        if next.version != c.expected_version { return Err("Stale visit; refresh before retrying".into()); }
        let value = c.value.as_deref().unwrap_or("");
        let gate = || match value { "confirmed" => Ok(Gate::Confirmed), "pending" => Ok(Gate::Pending), "unknown" => Ok(Gate::Unknown), _ => Err("Invalid gate") };
        match (c.role.as_str(), c.action.as_str()) {
            ("shop", action @ ("inspect_pass" | "inspect_fail" | "inspect_dispute" | "inspect_resolve"))
                if matches!(next.stage, Stage::Quality | Stage::Disposition) => next.record_inspection(action, value)?,
            ("shop", "advance") if next.stage == Stage::Quality && !next.quality_clear() =>
                return Err("Current inspection pass required".into()),
            ("csr", "advance") if next.stage == Stage::Disposition && !next.quality_clear() =>
                return Err("Current inspection pass required".into()),
            ("csr", "approval") if !matches!(next.stage, Stage::Repair | Stage::Quality | Stage::Disposition | Stage::Closed) => next.approval = gate()?,
            ("csr", "materials") if !matches!(next.stage, Stage::Repair | Stage::Quality | Stage::Disposition | Stage::Closed) => next.materials = gate()?,
            ("csr", "advance") => next.stage = match next.stage {
                Stage::Intake => Stage::Inspection, Stage::Inspection => Stage::Estimate,
                Stage::Estimate => Stage::AwaitingApproval,
                Stage::AwaitingApproval if next.approval == Gate::Confirmed => Stage::Cleaning,
                Stage::Disposition => Stage::Closed, _ => return Err("CSR transition not permitted".into()),
            },
            ("shop", "advance") => next.stage = match next.stage {
                Stage::Cleaning => Stage::Ready,
                Stage::Repair => { next.bay = None; Stage::Quality },
                Stage::Quality => Stage::Disposition, _ => return Err("Shop transition not permitted".into()),
            },
            ("shop", "start") if next.ready() => {
                let bay: u32 = value.parse().map_err(|_| "Invalid bay")?;
                let f = self.facilities.iter().find(|f| f.name == next.facility).ok_or("Unknown facility")?;
                if bay == 0 || bay > f.bays { return Err("Bay out of range".into()); }
                let active: Vec<_> = self.visits.iter().filter(|v| v.facility == next.facility && v.stage == Stage::Repair).collect();
                if active.len() >= f.crews as usize || active.iter().any(|v| v.bay == Some(bay)) {
                    return Err("Bay or crew unavailable".into());
                }
                next.bay = Some(bay); next.stage = Stage::Repair;
            },
            ("shop", "found_work") if next.stage == Stage::Repair => {
                let days: u32 = value.parse().map_err(|_| "Invalid remaining duration")?;
                if !(1..=60).contains(&days) { return Err("Remaining days must be 1–60".into()); }
                next.repair_days = days;
            },
            ("scheduler", "commit") if next.stage != Stage::Closed => {
                next.committed_day = if value.is_empty() { None } else {
                    let day: u32 = value.parse().map_err(|_| "Invalid outbound day")?;
                    if day > 365 { return Err("Day must be 0–365".into()); } Some(day)
                };
            },
            ("scheduler", "priority") => {
                let p: u32 = value.parse().map_err(|_| "Invalid priority")?;
                if p > 5 { return Err("Priority must be 0–5".into()); } next.priority = p;
            },
            ("csr" | "scheduler" | "shop", "note") => {
                if value.chars().count() > 1000 { return Err("Note exceeds 1000 characters".into()); }
                next.note = value.to_string();
            },
            _ => return Err("Action not allowed for this role or current stage".into()),
        }
        next.version += 1;
        self.revision += 1;
        self.visits[i] = next;
        self.audit.push(Audit { revision: self.revision, visit_id: c.visit_id, role: c.role, action: c.action, at: chrono::Utc::now().to_rfc3339() });
        Ok(())
    }
}
pub fn demo() -> Workspace {
    let facilities = ["Thornfield", "Harwick", "Delverton"].iter().map(|n| Facility { name: n.to_string(), bays: 4, crews: 3 }).collect::<Vec<_>>();
    let mut visits = Vec::new();
    for (fi, f) in facilities.iter().enumerate() {
        for j in 0..18 {
            let id = (fi * 18 + j + 1) as u64;
            let stage = match j { 0..=1 => Stage::Repair, 2..=7 => Stage::Ready, 8..=10 => Stage::AwaitingApproval, 11..=12 => Stage::Cleaning, 13 => Stage::Quality, 14 => Stage::Disposition, 15 => Stage::Intake, 16 => Stage::Inspection, _ => Stage::Estimate };
            let approval = if matches!(stage, Stage::Repair | Stage::Ready | Stage::Cleaning | Stage::Quality | Stage::Disposition) { Gate::Confirmed } else { Gate::Pending };
            let materials = if j == 5 || j == 9 { Gate::Pending } else if j >= 15 { Gate::Unknown } else { Gate::Confirmed };
            visits.push(Visit { id, car: format!("DEMO {:06}", 120000 + id), facility: f.name.clone(), customer: ["Atlas", "Meridian", "Northstar"][j % 3].into(), stage, approval, materials,
                repair_days: (j % 5 + 2) as u32, priority: (j % 4) as u32, age_days: (j * 3 + 4) as u32,
                committed_day: if j % 4 == 0 { Some((j + 5) as u32) } else { None }, bay: if j < 2 { Some(j as u32 + 1) } else { None },
                note: if j == 5 { "Waiting for material confirmation".into() } else { String::new() }, version: 0, inspections: Vec::new() });
        }
    }
    Workspace { revision: 0, anchor: chrono::Utc::now().date_naive().to_string(), facilities, visits, audit: vec![] }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn stale_and_occupied_rejected() {
        let mut w = demo();
        let command = |version, bay: &str| Command { visit_id: 3, expected_version: version, role: "shop".into(), action: "start".into(), value: Some(bay.into()) };
        assert!(w.apply(command(0,"1")).is_err());
        assert!(w.apply(command(0,"3")).is_ok());
        assert!(w.apply(command(0,"4")).is_err());
    }
    #[test] fn blocked_cannot_start() {
        let mut w=demo();
        assert!(w.apply(Command { visit_id: 6, expected_version: 0, role: "shop".into(), action: "start".into(), value: Some("3".into()) }).is_err());
    }
}
