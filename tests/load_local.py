"""Actual 50 concurrent POSTs; baseline is a synthetic blocking handler."""
import asyncio,time,sys,json,uuid
import httpx
from fastapi import FastAPI
baseline=FastAPI()
@baseline.post("/generate")
async def block():
    await asyncio.sleep(.2)
    return {"status":"synthetic completion"}
def percentiles(times):
    a=sorted(times);return {"p50_ms":round(a[len(a)//2],2),"p95_ms":round(a[min(len(a)-1,int(len(a)*.95))],2)}
async def main(api,base):
    async with httpx.AsyncClient(trust_env=False,timeout=20,limits=httpx.Limits(max_connections=80)) as http:
        users=await asyncio.gather(*[http.post(api+"/api/signup") for _ in range(50)])
        tokens=[u.json()["token"] for u in users]
        async def measure(url,queued):
            async def one(i):
                t=time.perf_counter();r=await http.post(url,headers={"Authorization":"Bearer "+tokens[i]},json={"prompt":"synthetic","idempotency_key":str(uuid.uuid4())});return r.status_code,(time.perf_counter()-t)*1000
            start=time.perf_counter();out=await asyncio.gather(*[one(i) for i in range(50)]);total=time.perf_counter()-start
            good=sum(200<=status<300 for status,_ in out)
            return {"users":50,"success":good,"failed":50-good,"elapsed_s":round(total,3),"accepted_per_s":round(good/total,2),**percentiles([ms for _,ms in out])}
        b=await measure(base+"/generate",False)
        a=await measure(api+"/api/generate",True)
        print(json.dumps({"baseline_blocking_model":b,"queued_acceptance":a},indent=2))
if __name__=="__main__":asyncio.run(main(sys.argv[1],sys.argv[2]))
