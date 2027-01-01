"""Separate process; long work never runs inside the request handler."""
import os,time,random,json,uuid
from . import db

def log(event,**fields):
    print(json.dumps({"event":event,"time":time.time(),**fields}),flush=True)

def run():
    db.init(); name=str(uuid.uuid4())
    delay=os.getenv("DEMO_DELAY_SECONDS")
    while True:
        db.heartbeat(name)
        j=db.claim()
        if not j:
            time.sleep(.15); continue
        log("job_claimed",job_id=j["id"],attempt=j["attempts"])
        seconds=float(delay) if delay is not None else random.randint(30,90)
        if not 0<=seconds<=90: raise ValueError("DEMO_DELAY_SECONDS must be 0–90")
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            time.sleep(min(.5,max(0,end-time.monotonic())))
            db.heartbeat(name)
        result=db.finish(j,not bool(j["fail"]))
        log("job_finished",job_id=j["id"],status=result)

if __name__=="__main__": run()
