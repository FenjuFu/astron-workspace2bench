import io,json,tempfile,unittest
from pathlib import Path
from collections import Counter
import bench50 as b, workspace2bench as w
import integrations as g

class Bench50Tests(unittest.TestCase):
    def test_task_set(self):
        tasks=b.make_tasks()
        self.assertEqual(len(tasks),50)
        self.assertEqual(len({t["id"] for t in tasks}),50)
        self.assertEqual(set(Counter(t["family"] for t in tasks).values()),{5})
        self.assertEqual(w.digest(tasks),w.digest(b.make_tasks()))
        generated=Path(b.ROOT/"assets/tasks-v2.jsonl")
        self.assertEqual([json.loads(line) for line in generated.read_text().splitlines()],tasks)
        for t in tasks:
            self.assertEqual(b.messages(t,t["files"],b.COMPACT)[1]["content"],t["prompt"]+"\nFILES:\n"+"\n".join(n+": "+v for n,v in t["files"].items()))
            with tempfile.TemporaryDirectory() as td:
                ws=w.Workspace(t,Path(td)/"ws")
                ans={c["key"]:c["expected"] for c in t["checks"]}
                ws.execute({"tool":"write","path":"result.json","content":w.canonical(ans)})
                self.assertTrue(ws.grade()["passed"])
    def test_astron_receipt(self):
        task=b.make_tasks()[0];expected={c["key"]:c["expected"] for c in task["checks"]}
        for route in ["agent","rpa"]:
            def opener(req,timeout):
                self.assertEqual(req.full_url,"https://example.invalid/workflow/v1/chat/completions")
                self.assertEqual(req.headers["Authorization"],"Bearer fake-key:fake-secret")
                payload=json.loads(req.data)
                self.assertEqual(payload["flow_id"],route+"-flow")
                self.assertFalse(payload["stream"])
                query=json.loads(payload["parameters"]["query"])
                self.assertNotIn("checks",query)
                return io.BytesIO(json.dumps({"status":"completed","code":0,"runId":"TEST-ONLY","sessionId":payload["sessionId"],"choices":[{"message":{"content":json.dumps(expected)}}]}).encode())
            client=g.AstronWorkflow(route,"https://example.invalid","fake-key","fake-secret",route+"-flow",opener=opener)
            with tempfile.TemporaryDirectory() as tmp:
                r=g.run_astron(task,route,client,Path(tmp)/"run",True)
                self.assertTrue(r["success"])
                trace=Path(tmp)/"run/trace.jsonl"
                self.assertTrue(w.replay(task,trace)["verified"])
                self.assertNotIn("fake-secret",trace.read_text())
    def test_astron_rejects_unfinished(self):
        task=b.make_tasks()[0]
        with tempfile.TemporaryDirectory() as tmp:
            client=g.AstronWorkflow("agent","https://example.invalid","x","y","flow",opener=lambda *a,**kw:io.BytesIO(b'{"status":"running"}'))
            r=g.run_astron(task,"agent",client,Path(tmp)/"run")
            self.assertFalse(r["success"]);self.assertEqual(r["status"],"provider_error")
    def test_quality_gate(self):
        good={"replay_verified":True,"success":True,"score":1.0,"source_kind":"synthetic","training_eligible":False}
        self.assertTrue(g.quality_filter(good))
        for key,value in [("success",False),("score",.5),("replay_verified",False),("training_eligible",True),("source_kind","private")]:
            self.assertFalse(g.quality_filter(dict(good,**{key:value})))

if __name__=="__main__":unittest.main()
