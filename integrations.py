"""Astron public workflow gateway and OpenDCAI DataFlow bridge.

Live Astron calls are opt-in and require a published workflow; no credentials
are stored here. The RPA route must point to a workflow with an RPA node.
"""
from __future__ import annotations
import argparse, json, os, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import workspace2bench as w
import bench50 as b

class AstronWorkflow:
    """Official Agent workflow/v1/chat/completions contract, no guessed RPA API."""
    def __init__(self, route, base_url, key, secret, flow_id, opener=urlopen):
        if route not in ("agent","rpa"): raise ValueError("unknown workflow route")
        u=urlparse(base_url)
        if not u.netloc or u.username or u.password or u.query or u.fragment or (u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("localhost","127.0.0.1","::1"))):
            raise ValueError("HTTPS required except loopback")
        if not key or not secret or not flow_id: raise ValueError("missing published workflow configuration")
        self.route,self.endpoint,self.flow_id=route,base_url.rstrip("/")+"/workflow/v1/chat/completions",flow_id
        self.authorization="Bearer "+key+":"+secret
        self.opener=opener

    @classmethod
    def from_env(cls, route):
        flow="ASTRON_RPA_FLOW_ID" if route=="rpa" else "ASTRON_FLOW_ID"
        return cls(route,os.environ["ASTRON_BASE_URL"],os.environ["ASTRON_API_KEY"],os.environ["ASTRON_API_SECRET"],os.environ[flow])

    def invoke(self, task, files, skill=""):
        # The published workflow must accept 'query' and return JSON content.
        # Fresh session and UID isolate every task.
        session=uuid.uuid4().hex; uid="workspace2bench-"+uuid.uuid4().hex
        query=w.canonical({"task_id":task["id"],"messages":b.messages(task,files,skill),"workspace":files,"output":"result.json"})
        body={"flow_id":self.flow_id,"uid":uid,"sessionId":session,"stream":False,"parameters":{"query":query}}
        req=Request(self.endpoint,data=w.canonical(body).encode(),headers={"Content-Type":"application/json","Authorization":self.authorization},method="POST")
        start=time.perf_counter()
        with self.opener(req,timeout=180) as r: response=json.load(r)
        if response.get("status")!="completed" or response.get("code") not in (None,0,"0"):
            raise ValueError("workflow not completed successfully")
        content=response["choices"][0]["message"]["content"]
        if not isinstance(content,str) or not response.get("runId"): raise ValueError("missing workflow receipt")
        return content,{"workflow_route":self.route,"run_id":response["runId"],"session_id":response.get("sessionId"),"latency_s":time.perf_counter()-start,"prompt_tokens":None,"completion_tokens":None,"cost_usd":None}

def run_astron(task, route, adapter, output, skill=False):
    """Replayable workspace receipt; RPA execution proof requires workflow logs."""
    run=Path(output);run.mkdir(parents=True,exist_ok=False)
    work=w.Workspace(task,run/"workspace")
    header={"schema":1,"version":"0.2.0","task_id":task["id"],"task_sha256":w.digest(task),"family":task["family"],"initial_state":work.state(),"backend":"astron-"+route,"model_label":"workflow-configured","model_id":"workflow-configured","model_revision":None,"skill_enabled":skill,"skill_sha256":w.digest(b.COMPACT) if skill else None,"skill_origin":"local:optimized-evidence-check/v1" if skill else None,"protocol":"astron-workflow-snapshot","seed":None}
    trace=w.Trace(run/"trace.jsonl",header); start=time.perf_counter(); count=0; receipt={}; finished=False
    try:
        files={}
        for name in sorted(task["files"]):
            files[name]=b.observed(trace,work,{"tool":"read","path":name})["content"];count+=1
        try: raw,receipt=adapter.invoke(task,files,b.COMPACT if skill else "")
        except Exception as e: trace.add("provider_error",{"error_type":type(e).__name__,"state":work.state()})
        else:
            b.observed(trace,work,{"tool":"write","path":"result.json","content":raw},raw,receipt,"published-workflow");count+=1
            b.observed(trace,work,{"tool":"finish"});count+=1;finished=True
        grade=work.grade()
        result={"header":header,"status":"finished" if finished else "provider_error","finished":finished,"grade":grade,"success":finished and grade["passed"],"turns":count,"prompt_tokens":None,"completion_tokens":None,"inference_latency_s":receipt.get("latency_s"),"cost_usd":None,"wall_seconds":time.perf_counter()-start,"final_state":work.state()}
        trace.add("final",result);w.dump(run/"result.json",result)
    finally:trace.close()
    w.replay(task,run/"trace.jsonl")
    return result

def trajectory_rows(run_root):
    """Independently replay every trace before emission; never include answer keys."""
    tasks={t["id"]:t for t in b.make_tasks()}
    for path in sorted(Path(run_root).rglob("trace.jsonl")):
        rows=w.records(path);header=rows[0]["payload"];final=rows[-1]["payload"];task=tasks[header["task_id"]]
        w.replay(task,path)
        yield {"task_id":task["id"],"family":task["family"],"source_kind":task["source"]["kind"],"license":task["source"]["license"],"task_sha256":w.digest(task),"protocol":header["protocol"],"backend":header["backend"],"model_id":header["model_id"],"skill_enabled":header["skill_enabled"],"replay_verified":True,"success":final["success"],"score":final["grade"]["score"],"training_eligible":False,"candidate_for_training_review":False,"prompt":task["prompt"],"steps":[{"actor":r["payload"].get("actor","agent"),"action":r["payload"]["action"],"observation":r["payload"]["observation"]} for r in rows if r["kind"]=="turn"]}

def quality_filter(row):
    return bool(row.get("replay_verified") is True and row.get("success") is True and row.get("score")==1.0 and row.get("source_kind")=="synthetic" and row.get("training_eligible") is False)

def dataflow_export(run_root,out,cache):
    """Use real DataFlow registry, OperatorABC and LazyFileStorage (not a mock)."""
    from dataflow.core import OperatorABC
    from dataflow.utils import OPERATOR_REGISTRY
    from dataflow.utils.storage import LazyFileStorage
    import pandas as pd
    @OPERATOR_REGISTRY.register()
    class WorkspaceReplayQualityFilter(OperatorABC):
        def run(self,storage):
            data=storage.read("dataframe")
            selected=data.loc[data.apply(lambda r: quality_filter(r.to_dict()),axis=1)].copy() if len(data) else data
            storage.write(selected)
            return selected
    rows=list(trajectory_rows(run_root))
    if not rows: raise ValueError("no verified trajectories")
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    source=cache/"verified-input.jsonl";source.write_text("".join(w.canonical(r)+"\n" for r in rows))
    storage=LazyFileStorage(first_entry_file_name=str(source),cache_path=str(cache),file_name_prefix="workspace",cache_type="jsonl",save_on_exit=False)
    operator=WorkspaceReplayQualityFilter()
    selected=operator.run(storage.step())
    exported=selected.to_dict(orient="records")
    # Preserve original JSON values and schema rather than pandas type coercions.
    expected=[r for r in rows if quality_filter(r)]
    if len(exported)!=len(expected):raise ValueError("DataFlow filter count mismatch")
    key=lambda r:(r["task_id"],r["model_id"],r["skill_enabled"],r["backend"])
    if sorted(map(key,exported))!=sorted(map(key,expected)):raise ValueError("DataFlow selection mismatch")
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text("".join(w.canonical(r)+"\n" for r in expected))
    return {"input_replayed":len(rows),"selected_successful":len(expected),"excluded":len(rows)-len(expected),"training_eligible":0,"operator":"WorkspaceReplayQualityFilter"}

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="command",required=True)
    a=s.add_parser("astron");a.add_argument("--route",choices=["agent","rpa"],required=True);a.add_argument("--task",required=True);a.add_argument("--out",required=True);a.add_argument("--skill",action="store_true")
    d=s.add_parser("dataflow");d.add_argument("--runs",required=True);d.add_argument("--out",required=True);d.add_argument("--cache",default="runs/dataflow-cache")
    args=p.parse_args()
    if args.command=="astron":
        task=next(t for t in b.make_tasks() if t["id"]==args.task)
        result=run_astron(task,args.route,AstronWorkflow.from_env(args.route),args.out,args.skill)
        print(w.canonical({"success":result["success"],"status":result["status"]}))
    else:print(w.canonical(dataflow_export(args.runs,args.out,args.cache)))
if __name__=="__main__":main()
