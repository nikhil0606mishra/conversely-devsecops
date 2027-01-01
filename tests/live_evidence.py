"""Run local synthetic stack, capture measured load results and dashboard evidence."""
import os,sys,time,tempfile,subprocess,json,secrets
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]; os.chdir(ROOT)
out=ROOT/os.getenv("EVIDENCE_DIR","evidence"); out.mkdir(exist_ok=True)
api="http://127.0.0.1:8781";baseline="http://127.0.0.1:8782";proc=[]
def start(args,env,log):
    stream=open(out/log,"w");p=subprocess.Popen([sys.executable,*args],env=env,stdout=stream,stderr=subprocess.STDOUT);proc.append((p,stream));return p
def wait(http,url):
    for i in range(100):
        try:
            if http.get(url,timeout=.5).status_code<500:return
        except httpx.HTTPError: pass
        time.sleep(.15)
    raise RuntimeError("server readiness timeout")
with tempfile.TemporaryDirectory() as tmp:
    token=secrets.token_urlsafe(32);env=os.environ|{"DB_PATH":str(Path(tmp)/"demo.sqlite"),"OPS_TOKEN":token,"DEMO_DELAY_SECONDS":"0.2","PUBLIC_API_BASE":"/api"}
    env["PYTHONPATH"]=str(ROOT)
    try:
        start(["-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8781"],env,"api.log")
        with httpx.Client(trust_env=False) as http:
            wait(http,api+"/health")
            start(["-m","uvicorn","tests.load_local:baseline","--host","127.0.0.1","--port","8782"],env,"baseline.log")
            wait(http,baseline+"/docs")
            for index in range(int(os.getenv("WORKERS","1"))):
                start(["-m","app.worker"],env,f"worker-{index+1}.log")
            load=subprocess.run([sys.executable,"tests/load_local.py",api,baseline],check=True,text=True,capture_output=True,env=env)
            report=json.loads(load.stdout); report["workers"]=int(os.getenv("WORKERS","1")); auth={"Authorization":"Bearer "+token}
            drain_start=time.monotonic()
            report["queue_after_burst"]=http.get(api+"/api/ops",headers=auth).json()
            print(json.dumps(report,indent=2));(out/"load-results.json").write_text(json.dumps(report,indent=2))
            # Wait until worker finishes all jobs, observing bounded deadline.
            for _ in range(150):
                snapshot=http.get(api+"/api/ops",headers=auth).json()
                if snapshot["queued"]==snapshot["running"]==0:break
                time.sleep(.15)
            report["queue_after_drain"]=snapshot; report["post_burst_drain_seconds"]=round(time.monotonic()-drain_start,2);(out/"load-results.json").write_text(json.dumps(report,indent=2))
            def screenshot(page,target):
                page.goto(api+"/ops");page.get_by_label("Operations token").fill(token);page.get_by_role("button",name="Connect").click();page.get_by_text("Connected",exact=False).wait_for();page.screenshot(path=str(out/target),full_page=True)
            (out/"dashboard-metrics.json").write_text(json.dumps(snapshot,indent=2))
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1280,"height":900})
                    screenshot(page,"dashboard.png")
                    browser.close()
            except Exception as exc:
                (out/"browser-limitation.txt").write_text("Local Chromium unavailable; no browser screenshot was captured. JSON metrics are genuine. "+type(exc).__name__)
            for _ in range(6):http.get(api+"/api/me")
            security=http.get(api+"/api/ops",headers=auth).json()
            (out/"security-alert.json").write_text(json.dumps(security,indent=2))
            # Restart with intentionally bad frontend configuration, same synthetic state.
            proc[0][0].terminate();proc[0][0].wait(timeout=5)
            badenv=env|{"PUBLIC_API_BASE":"http://localhost:8000/api"}
            start(["-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8781"],badenv,"api-bad-config.log")
            wait(http,api+"/health")
            observed=http.get(api+"/api/ops",headers=auth).json()
            (out/"frontend-alert.json").write_text(json.dumps(observed,indent=2))
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(headless=True,args=["--no-sandbox"])
                    page=browser.new_page(viewport={"width":1280,"height":900});screenshot(page,"frontend-alert.png");browser.close()
            except Exception: pass
    finally:
        for p,stream in reversed(proc):
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill()
            stream.close()
