# Run: locust -f tests/locustfile.py --headless -u 50 -r 50 -t 10s --host http://127.0.0.1:8000
from locust import HttpUser,task,between
import uuid
class DemoUser(HttpUser):
    wait_time=between(1,2)
    def on_start(self):
        r=self.client.post("/api/signup");self.headers={"Authorization":"Bearer "+r.json()["token"]}
    @task
    def generate(self):
        self.client.post("/api/generate",json={"prompt":"synthetic test","idempotency_key":str(uuid.uuid4())},headers=self.headers)
