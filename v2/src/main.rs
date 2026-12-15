mod domain;
mod planner;
mod scenario;
use axum::{Router,Json,extract::{State,Query},http::StatusCode,response::{Html,IntoResponse},routing::{get,post}};
use domain::{Workspace,Command};
use serde::Deserialize;
use std::{sync::{Arc,Mutex},path::PathBuf};
type Shared=Arc<Mutex<Store>>;
type ApiError=(StatusCode,String);
struct Store{db:rusqlite::Connection,workspace:Workspace}
fn err(e:impl std::fmt::Display)->ApiError{(StatusCode::INTERNAL_SERVER_ERROR,e.to_string())}
fn bad(e:String)->ApiError{(StatusCode::BAD_REQUEST,e)}
impl Store{
 fn open(path:PathBuf)->Result<Self,Box<dyn std::error::Error>>{
  let db=rusqlite::Connection::open(path)?;
  db.execute_batch("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL);")?;
  let saved=db.query_row("SELECT payload FROM workspace WHERE id=1",[],|r|r.get::<_,String>(0));
  let workspace=match saved{Ok(s)=>serde_json::from_str(&s)?,Err(rusqlite::Error::QueryReturnedNoRows)=>domain::demo(),Err(e)=>return Err(e.into())};
  let s=Self{db,workspace};s.persist(&s.workspace)?;Ok(s)
 }
 fn persist(&self,w:&Workspace)->Result<(),Box<dyn std::error::Error>>{
  self.db.execute("INSERT INTO workspace(id,payload) VALUES(1,?1) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",[serde_json::to_string(w)?])?;Ok(())
 }
}
async fn home()->Html<&'static str>{Html(include_str!("../web/index.html"))}
async fn workspace(State(s):State<Shared>)->Result<Json<Workspace>,ApiError>{Ok(Json(s.lock().map_err(err)?.workspace.clone()))}
fn commit(s: &Shared, apply: impl FnOnce(&mut Workspace) -> Result<(), String>) -> Result<Json<Workspace>, ApiError> {
 let mut store=s.lock().map_err(err)?;
 let mut next=store.workspace.clone();
 apply(&mut next).map_err(bad)?;
 store.persist(&next).map_err(err)?;
 store.workspace=next.clone();Ok(Json(next))
}
async fn command(State(s):State<Shared>,Json(c):Json<Command>)->Result<Json<Workspace>,ApiError>{
 commit(&s, |next| next.apply(c))
}
async fn intake(State(s): State<Shared>, Json(request): Json<domain::DemoIntake>) -> Result<Json<Workspace>, ApiError> {
 commit(&s, |next| next.intake(request))
}
#[derive(Deserialize)]struct PlanQuery{facility:String,force:Option<u64>}
async fn plan(State(s):State<Shared>,Query(q):Query<PlanQuery>)->Result<Json<planner::Comparison>,ApiError>{
 let w=s.lock().map_err(err)?.workspace.clone();
 let f=w.facilities.iter().find(|f|f.name==q.facility).ok_or_else(||bad("Unknown facility".into()))?;
 Ok(Json(planner::compare(&w,f,q.force).map_err(bad)?))
}
#[derive(Deserialize)]
struct HoldQuery { facility: String, visit_id: u64 }

async fn materials_hold(State(s): State<Shared>, Query(q): Query<HoldQuery>)
    -> Result<Json<scenario::MaterialsHold>, ApiError>
{
    let snapshot = s.lock().map_err(err)?.workspace.clone();
    scenario::materials_hold(snapshot, &q.facility, q.visit_id).map(Json).map_err(bad)
}

#[derive(Deserialize)]
struct FacilityQuery { facility: String }

async fn one_fewer_crew(State(s): State<Shared>, Query(q): Query<FacilityQuery>)
    -> Result<Json<scenario::CrewReduction>, ApiError>
{
    let snapshot = s.lock().map_err(err)?.workspace.clone();
    scenario::one_fewer_crew(&snapshot, &q.facility).map(Json).map_err(bad)
}

async fn health()->impl IntoResponse{(StatusCode::OK,"ok")}
#[tokio::main]async fn main()->Result<(),Box<dyn std::error::Error>>{
 let db=std::env::var_os("KRONIX_DB").map(PathBuf::from).unwrap_or_else(||"kronix-demo.db".into());
 let state=Arc::new(Mutex::new(Store::open(db)?));
 let app=Router::new().route("/",get(home)).route("/health",get(health)).route("/api/workspace",get(workspace)).route("/api/command",post(command)).route("/api/intake",post(intake)).route("/api/plan",get(plan)).route("/api/scenarios/materials-hold",get(materials_hold)).route("/api/scenarios/one-fewer-crew",get(one_fewer_crew)).with_state(state);
 // Deliberately loopback-only: demo roles are not authenticated identities.
 let listener=tokio::net::TcpListener::bind("127.0.0.1:8080").await?;
 println!("Kronix demo: http://127.0.0.1:8080");
 axum::serve(listener,app).await?;Ok(())
}
