import contextlib, hashlib, http.server, json, os, tempfile, threading, unittest
from pathlib import Path
import workspace2bench as w

class TestBench(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.task=w.fixtures()[0]
    def tearDown(self): self.tmp.cleanup()
    def run_fixture(self, backend=None):
        return w.run_one(self.task,backend or w.ScriptedBackend(),"scripted","test",None,None,None,None,None,42,self.root/"run",12,512)
    def test_manifest_and_tamper(self):
        tasks=w.build(self.root/"tasks")
        self.assertEqual(len(w.read_tasks(self.root/"tasks")),4)
        t=tasks[0]; t["prompt"]="changed"; w.dump(self.root/"tasks"/(t["id"]+".json"),t)
        with self.assertRaises(ValueError): w.read_tasks(self.root/"tasks")
    def test_reset_and_sandbox(self):
        a=w.Workspace(self.task,self.root/"a")
        b=w.Workspace(self.task,self.root/"b")
        self.assertEqual(a.state(),b.state())
        self.assertFalse(a.execute({"tool":"read","path":"../secret"})["ok"])
        self.assertFalse(a.execute({"tool":"write","path":"policy.txt","content":"changed"})["ok"])
        self.assertFalse(a.execute({"tool":"write","path":"/tmp/out","content":"x"})["ok"])
        self.assertEqual(a.state(),b.state())
        self.assertFalse(a.execute({"tool":"exec","cmd":"id"})["ok"])
    def test_partial_credit_and_strict_types(self):
        a=w.Workspace(self.task,self.root/"a")
        a.execute({"tool":"write","path":"result.json","content":json.dumps({"approved_cents":2000,"approved_count":2,"rejected_count":False,"approved_ids":[]})})
        self.assertEqual(a.grade()["score"],0.5)
        self.assertFalse(a.grade()["passed"])
        a.execute({"tool":"write","path":"result.json","content":"{\"approved_count\":NaN}"})
        self.assertEqual(a.grade()["score"],0)
    def test_run_replay(self):
        result=self.run_fixture()
        self.assertTrue(result["success"])
        self.assertIsNone(result["prompt_tokens"])
        trace=self.root/"run"/"trace.jsonl"
        self.assertTrue(w.replay(self.task,trace)["verified"])
        rows=trace.read_text().splitlines(); rows[2]=rows[2].replace("read","hack")
        trace.write_text("\n".join(rows)+"\n")
        with self.assertRaises(ValueError): w.replay(self.task,trace)
    def test_replay_semantic_tamper_even_rehashed(self):
        self.run_fixture(); trace=self.root/"run"/"trace.jsonl"
        rows=[json.loads(x) for x in trace.read_text().splitlines()]
        rows[2]["payload"]["observation"]={"ok":True,"content":"forged"}
        prev="0"*64
        for row in rows:
            row.pop("hash"); row["previous"]=prev; row["hash"]=w.digest(row); prev=row["hash"]
        trace.write_text("\n".join(w.canonical(row) for row in rows)+"\n")
        with self.assertRaises(ValueError): w.replay(self.task,trace)
    def test_provider_error(self):
        class Broken:
            def next(self,*x): raise RuntimeError("private details should not be persisted")
        result=self.run_fixture(Broken())
        self.assertEqual(result["status"],"provider_error")
        self.assertFalse(result["success"])
        trace=self.root/"run"/"trace.jsonl"
        self.assertNotIn("private details",trace.read_text())
        self.assertTrue(w.replay(self.task,trace)["verified"])
    def test_local_http_adapter_and_skill_injection(self):
        seen=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append(body)
                self.assert_path=self.path
                reply={"id":"mock","choices":[{"message":{"content":w.canonical({"tool":"finish"})}}],"usage":{"prompt_tokens":50,"completion_tokens":5},"model":"mock"}
                data=json.dumps(reply).encode()
                self.send_response(200); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            backend=w.OpenAIBackend(f"http://127.0.0.1:{server.server_port}/v1",None,"mock",42,512,1,2,"fixture")
            skill,sha=w.skill_file(w.ROOT/"skills/workspace-data-checks")
            result=w.run_one(self.task,backend,"http-test","test","mock","fixture",skill,sha,{"kind":"local_bundle"},42,self.root/"http",12,512)
            self.assertEqual(result["prompt_tokens"],50)
            self.assertAlmostEqual(result["cost_usd"],0.00006)
            self.assertFalse(result["success"])
            self.assertIn("Pinned Skill instructions",seen[0]["messages"][0]["content"])
            self.assertNotIn("approved_cents\":2000",str(seen[0]))
            self.assertTrue(w.replay(self.task,self.root/"http"/"trace.jsonl")["verified"])
        finally: server.shutdown(); server.server_close(); thread.join()
    def test_dataset_export_replay_gate(self):
        w.pack([self.task], self.root/"tasks","test")
        self.run_fixture()
        w.export_dataset(self.root/"tasks",self.root/"run",self.root/"dataset.jsonl")
        sample=json.loads((self.root/"dataset.jsonl").read_text())
        self.assertEqual(sample["backend"],"scripted")
        self.assertFalse(sample["training_eligible"])
        self.assertNotIn("expected",sample)
        self.assertTrue(sample["success"])
    def test_native_spark_tag_adapter_is_bounded(self):
        tag="<tool_call>read<arg_key>path</arg_key><arg_value>policy.txt</arg_value></tool_call>"
        with self.assertRaises(ValueError): w.parse_action(tag,"json")
        self.assertEqual(w.parse_action(tag,"spark-json-tags"),{"tool":"read","path":"policy.txt"})
        work=w.Workspace(self.task,self.root/"tag")
        self.assertTrue(work.execute(w.parse_action(tag,"spark-json-tags"))["ok"])
        bad=tag.replace("policy.txt","../outside.txt")
        self.assertFalse(work.execute(w.parse_action(bad,"spark-json-tags"))["ok"])
        with self.assertRaises(ValueError): w.parse_action("<tool_call>exec</tool_call>","spark-json-tags")
        with self.assertRaises(ValueError): w.parse_action(tag+tag,"spark-json-tags")
    def test_skill_file_and_custom_pack(self):
        text,sha=w.skill_file(w.ROOT/"skills/workspace-data-checks")
        self.assertEqual(sha,hashlib.sha256(text.encode()).hexdigest())
        w.pack([self.task],self.root/"custom","test provenance")
        self.assertEqual(w.read_tasks(self.root/"custom"),[self.task])

if __name__=="__main__": unittest.main()
