const el=id=>document.getElementById(id);let token="",base="/api",timer;
async function request(path,method="GET",body){
 const r=await fetch(base+path,{method,headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:body?JSON.stringify(body):undefined});
 if(!r.ok)throw new Error("Request failed: "+r.status);return r.json()
}
async function credits(){const d=await request("/me");el("credits").textContent="Balance "+d.balance+" · Reserved "+d.reserved+" · Available "+d.available}
fetch("/api/config").then(r=>r.json()).then(c=>base=c.api_base).catch(()=>el("feedback").textContent="Configuration unavailable");
el("signup").onclick=async()=>{try{const d=await request("/signup","POST");token=d.token;await credits()}catch(e){el("feedback").textContent=e.message}};
el("generate").onclick=async()=>{if(!token){el("feedback").textContent="Create a demo account first.";return}clearInterval(timer);try{
 const d=await request("/generate","POST",{prompt:el("prompt").value,idempotency_key:crypto.randomUUID(),simulate_failure:el("failure").checked});
 el("feedback").textContent="Job accepted. Generation runs in a separate worker.";
 async function poll(){try{const j=await request("/jobs/"+d.id);el("job").textContent=JSON.stringify(j,null,2);await credits();if(j.status==="succeeded"||j.status==="failed")clearInterval(timer)}catch(e){el("feedback").textContent=e.message;clearInterval(timer)}}
 timer=setInterval(poll,2500);await poll()
}catch(e){el("feedback").textContent=e.message}};
