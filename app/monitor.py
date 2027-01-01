"""Poll protected operational data and log changes independently of dashboard."""
import os,time,json,urllib.request
def run():
    previous={}
    while True:
        try:
            req=urllib.request.Request(os.getenv("MONITOR_URL","http://127.0.0.1:8000/api/ops"),headers={"Authorization":"Bearer "+os.environ["OPS_TOKEN"]})
            with urllib.request.urlopen(req,timeout=5) as response: data=json.load(response)
            for alert in data["alerts"]:
                if previous.get(alert["name"])!=alert["active"]:
                    print(json.dumps({"event":"alert_transition","time":time.time(),**alert}),flush=True)
                    previous[alert["name"]]=alert["active"]
        except Exception as e:
            print(json.dumps({"event":"monitor_error","type":type(e).__name__,"time":time.time()}),flush=True)
        time.sleep(15)
if __name__=="__main__":run()
