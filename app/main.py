import os,time,secrets,json,threading,hmac
from collections import deque,defaultdict
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI,HTTPException,Request,Header,Depends
from fastapi.responses import FileResponse,JSONResponse
from pydantic import BaseModel,Field
from . import db

WEB=Path(__file__).resolve().parents[1]/"web"
OPS=os.environ.get("OPS_TOKEN","")
BASE=os.environ.get("PUBLIC_API_BASE","/api")
RATE=int(os.environ.get("USER_RATE_PER_MINUTE","60"))
events=deque(maxlen=20000); buckets=defaultdict(deque); lock=threading.Lock()

@asynccontextmanager
async def lifespan(app):
    db.init()
    yield
app=FastAPI(title="Synthetic video job studio",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)

def rate(key,limit):
    now=time.monotonic()
    with lock:
        q=buckets[key]
        while q and q[0]<now-60:q.popleft()
        # Bound per-identity memory; test deployment is single API process.
        if len(q)>=limit: raise HTTPException(429,"Rate limit exceeded",headers={"Retry-After":"60"})
        q.append(now)

@app.middleware("http")
async def telemetry(request,call_next):
    start=time.perf_counter(); rid=secrets.token_hex(8);status=500; request.state.request_id=rid
    try:
        response=await call_next(request);status=response.status_code
        response.headers["X-Request-ID"]=rid
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'"
        return response
    finally:
        duration=round((time.perf_counter()-start)*1000,2)
        # No tokens, prompts, IP addresses or raw bodies in logs.
        route=request.scope.get("route")
        path=getattr(route,"path","unmatched")
        with lock: events.append({"time":time.time(),"status":status,"ms":duration,"route":path})
        print(json.dumps({"event":"http","request_id":rid,"route":path,"status":status,"duration_ms":duration}),flush=True)

def current(authorization:str|None=Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):raise HTTPException(401,"Authentication required")
    u=db.user(authorization[7:])
    if u is None:raise HTTPException(401,"Invalid token")
    rate("user:"+u["id"],RATE)
    return u

class Generate(BaseModel):
    prompt:str=Field(min_length=1,max_length=500)
    idempotency_key:str=Field(min_length=8,max_length=100)
    simulate_failure:bool=False

@app.get("/")
def home():return FileResponse(WEB/"index.html")
@app.get("/style.css")
def css():return FileResponse(WEB/"style.css",media_type="text/css")
@app.get("/studio.js")
def js():return FileResponse(WEB/"studio.js",media_type="text/javascript")
@app.get("/ops")
def ops_page():return FileResponse(WEB/"ops.html")
@app.get("/ops.js")
def ops_js():return FileResponse(WEB/"ops.js",media_type="text/javascript")
@app.get("/health")
def health():return {"ok":True}
@app.get("/api/config")
def config():return {"api_base":BASE}
@app.post("/api/signup",status_code=201)
def signup(request:Request):
    rate("signup:"+str(request.client.host if request.client else "local"),100)
    uid,token=db.signup()
    return {"user_id":uid,"token":token,"balance":100}
@app.get("/api/me")
def me(u=Depends(current)):return {"balance":u["balance"],"reserved":u["reserved"],"available":u["balance"]-u["reserved"]}
@app.post("/api/generate",status_code=202)
def generate(body:Generate,request:Request,u=Depends(current)):
    try:job,created=db.enqueue(u["id"],body.idempotency_key,body.prompt,body.simulate_failure)
    except ValueError as e:raise HTTPException(409,str(e))
    print(json.dumps({"event":"job_accepted","request_id":request.state.request_id,"job_id":job,"new":created}),flush=True)
    return {"id":job,"created":created}
@app.get("/api/jobs/{id}")
def job(id:str,u=Depends(current)):
    r=db.read_job(u["id"],id)
    if r is None:raise HTTPException(404,"Job not found")
    return r

def snapshot():
    now=time.time()
    with lock: recent=[e for e in events if e["time"]>now-300]
    gen=[e for e in recent if e["route"]=="/api/generate"]
    n=len(recent); vals=sorted(e["ms"] for e in recent)
    data=db.snapshot()
    data.update({"requests_5m":n,"requests_per_second":round(n/300,3),
         "error_rate":round(sum(e["status"]>=500 for e in recent)/max(1,n),3),
         "p95_ms":vals[min(len(vals)-1,int(len(vals)*.95))] if vals else 0,
         "auth_failures":sum(e["status"] in (401,403,404) for e in recent),
         "rate_limited":sum(e["status"]==429 for e in recent),
         "generation_errors":sum(e["status"]>=400 for e in gen),
         "job_failure_rate":round(data["failed"]/max(1,data["failed"]+data["succeeded"]),3),
         "frontend_config_ok":BASE=="/api"})
    data["alerts"]=[{"name":name,"active":bool(active),"action":action} for name,active,action in [
        ("Frontend configuration failure",BASE!="/api","Rollback frontend; restore same-origin /api configuration"),
        ("Queue backlog high",data["queued"]>30,"Inspect worker capacity and stalled leases"),
        ("Worker heartbeat stale",data["worker_age_seconds"] is None or data["worker_age_seconds"]>10,"Restart worker and reconcile expired leases"),
        ("Repeated authorization failures",data["auth_failures"]>=5,"Inspect request IDs and investigate access attempts"),
        ("Rate-limit spike",data["rate_limited"]>=5,"Review source traffic; tune edge controls"),
        ("Generation error ratio",len(gen)>=5 and data["generation_errors"]/len(gen)>.2,"Investigate generation errors and credit ledger")]]
    return data

@app.get("/api/ops")
def ops(authorization:str|None=Header(default=None)):
    if not OPS or not hmac.compare_digest(authorization or "", "Bearer "+OPS):raise HTTPException(403,"Ops access denied")
    return snapshot()
