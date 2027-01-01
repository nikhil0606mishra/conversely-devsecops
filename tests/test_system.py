import os,tempfile,unittest,time
from pathlib import Path
from fastapi.testclient import TestClient
from app import db,main

class SystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        db.DB=Path(self.tmp.name)/"test.db"
        main.OPS="test-only-token"; main.BASE="/api"; main.RATE=60
        main.events.clear();main.buckets.clear()
        self.client=TestClient(main.app);self.client.__enter__()
        self.a=self.client.post("/api/signup").json();self.b=self.client.post("/api/signup").json()
    def tearDown(self):
        self.client.__exit__(None,None,None);self.tmp.cleanup()
    def header(self,u=None):return {"Authorization":"Bearer "+(u or self.a)["token"]}
    def new(self,key="first-test",fail=False):
        return self.client.post("/api/generate",headers=self.header(),json={"prompt":"synthetic","idempotency_key":key,"simulate_failure":fail})
    def test_credit_idempotency_and_success(self):
        r=self.new();self.assertEqual(r.status_code,202);jid=r.json()["id"]
        self.assertEqual(self.new().json()["id"],jid)
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json(),{"balance":100,"reserved":1,"available":99})
        j=db.claim();self.assertEqual(db.finish(j,True),"succeeded")
        self.assertEqual(db.finish(j,True),"stale_lease")
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json(),{"balance":99,"reserved":0,"available":99})
    def test_failure_retries_release(self):
        jid=self.new(fail=True).json()["id"]
        for i in range(3):
            j=db.claim();self.assertEqual(j["attempts"],i+1);db.finish(j,False)
        self.assertEqual(self.client.get("/api/jobs/"+jid,headers=self.header()).json()["status"],"failed")
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json()["balance"],100)
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json()["reserved"],0)
    def test_object_level_authorization(self):
        jid=self.new().json()["id"]
        # Isolated intentionally insecure query represents the omitted ownership filter.
        with db.connect() as c: before=c.execute("SELECT id FROM jobs WHERE id=?",(jid,)).fetchone()
        self.assertIsNotNone(before)
        self.assertEqual(self.client.get("/api/jobs/"+jid,headers=self.header(self.b)).status_code,404)
        self.assertEqual(self.client.get("/api/jobs/"+jid).status_code,401)
        self.assertEqual(self.client.get("/api/jobs/"+jid,headers=self.header()).status_code,200)
    def test_scraping_and_admin_access(self):
        main.RATE=5
        codes=[self.client.get("/api/me",headers=self.header()).status_code for _ in range(12)]
        self.assertEqual(codes.count(200),5);self.assertEqual(codes.count(429),7)
        self.assertEqual(self.client.get("/api/ops",headers=self.header()).status_code,403)
        ops=self.client.get("/api/ops",headers={"Authorization":"Bearer "+main.OPS}).json()
        self.assertTrue(next(a["active"] for a in ops["alerts"] if a["name"]=="Rate-limit spike"))
    def test_stale_lease_recovery(self):
        jid=self.new().json()["id"];old=db.claim()
        with db.txn() as c:c.execute("UPDATE jobs SET lease_until=? WHERE id=?",(time.time()-1,jid))
        new=db.claim()
        self.assertEqual(db.finish(old,True),"stale_lease")
        self.assertEqual(db.finish(new,True),"succeeded")
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json()["balance"],99)
    def test_invalid_request_and_duplicate_conflict(self):
        self.assertEqual(self.new().status_code,202)
        r=self.client.post("/api/generate",headers=self.header(),json={"prompt":"different","idempotency_key":"first-test"})
        self.assertEqual(r.status_code,409)
        r=self.client.post("/api/generate",headers=self.header(),json={"prompt":"x"*501,"idempotency_key":"other-key"})
        self.assertEqual(r.status_code,422)
    def test_frontend_alert(self):
        main.BASE="http://localhost:8000/api"
        d=self.client.get("/api/ops",headers={"Authorization":"Bearer "+main.OPS}).json()
        self.assertTrue(next(a["active"] for a in d["alerts"] if a["name"]=="Frontend configuration failure"))
    def test_insufficient_credits(self):
        with db.txn() as c:c.execute("UPDATE users SET balance=0 WHERE id=?",(self.a["user_id"],))
        self.assertEqual(self.new().status_code,409)
        self.assertEqual(self.client.get("/api/me",headers=self.header()).json()["reserved"],0)
if __name__=="__main__":unittest.main()
