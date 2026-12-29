"""50 synthetic workspace tasks; controlled single-shot snapshot evaluation.

The harness, not the model, reads/writes workspace files. This protocol measures
structured task completion, not autonomous tool use. Existing interactive harness
remains in workspace2bench.py.
"""
import argparse, concurrent.futures, csv, io, json, os, time
from pathlib import Path
from urllib.request import Request, urlopen
from collections import Counter, defaultdict
import workspace2bench as w

ROOT=Path(__file__).resolve().parent
COMPACT="Check every rule against the supplied files; preserve types, ordering and identifiers. Verify each requested field before returning JSON."
SYSTEM="You solve workspace tasks from the supplied files. Return only one valid JSON object, no markdown, with the requested keys and value types. Do not invent data."
REV={"1.7B":"GGUF sha256:7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7","4B":"GGUF sha256:91cb2811aebb47ac916aa619d27d4cdd7f4143106b7917accb8ead4cd7f5cbd9"}

def task(tid,family,prompt,data,policy,expected):
    return w.validate({"schema":1,"id":tid,"family":family,"source":{"kind":"synthetic","license":"CC0-1.0","author":"Workspace2Bench contributors","generator":"bench50.py/v2"},"prompt":prompt,"files":{"data.json":w.canonical(data),"policy.txt":policy},"output":"result.json","checks":[{"key":k,"expected":v,"weight":1} for k,v in expected.items()]})

def make_tasks():
    out=w.fixtures()
    for i in range(3):
        rows=[{"id":f"I{j}","cents":100*(j+i+1),"status":"paid" if j%3!=1 else "pending"} for j in range(1,6)]
        cap=100*(i+4); approved=[r for r in rows if r["status"]=="paid" and r["cents"]<=cap]
        out.append(task(f"ledger-v2-{i}","ledger","Return approved_cents, approved_count, rejected_count, sorted approved_ids.",rows,f"Approve paid rows with cents <= {cap}; reject every other row.",{"approved_cents":sum(r["cents"] for r in approved),"approved_count":len(approved),"rejected_count":len(rows)-len(approved),"approved_ids":sorted(r["id"] for r in approved)}))
    for i in range(4):
        rows=[{"id":j+1,"severity":["high","medium","low"][(j+i)%3],"repro":(j+i)%4!=0} for j in range(5)]
        out.append(task(f"triage-v2-{i}","triage","Return sorted urgent, needs_info, backlog and integer total.",rows,"If repro is false, needs_info; otherwise high severity is urgent; all others backlog.",{"urgent":[r["id"] for r in rows if r["repro"] and r["severity"]=="high"],"needs_info":[r["id"] for r in rows if not r["repro"]],"backlog":[r["id"] for r in rows if r["repro"] and r["severity"]!="high"],"total":len(rows)}))
        checks={k:("fail" if (j+i)%4==0 else "pass") for j,k in enumerate(["tests","docs","security","license"])}
        if i==3: checks={k:"pass" for k in checks}
        ver=f"2.{i}.0"; failed=sorted(k for k,v in checks.items() if v!="pass")
        out.append(task(f"release-v2-{i}","release","Return boolean ready, sorted failed_checks, integer passed_count, version.",{"version":ver,"checks":checks},"Ready iff all checks pass. Copy version verbatim.",{"ready":not failed,"failed_checks":failed,"passed_count":len(checks)-len(failed),"version":ver}))
    for i in range(5):
        rows=[{"sku":f"S{j}","stock":(j*3+i)%10,"minimum":4} for j in range(1,5)]
        low=[r for r in rows if r["stock"]<r["minimum"]]
        out.append(task(f"inventory-{i}","inventory","Return sorted reorder_skus, units_needed, total_stock.",rows,"Reorder only below minimum. Units needed = sum of minimum minus stock for reorder items.",{"reorder_skus":sorted(r["sku"] for r in low),"units_needed":sum(r["minimum"]-r["stock"] for r in low),"total_stock":sum(r["stock"] for r in rows)}))
        rows=[{"id":f"T{j}","minutes":(j*15+i*5),"state":["closed","open","waiting"][(j+i)%3]} for j in range(1,6)]
        breach=[r for r in rows if r["state"]=="open" and r["minutes"]>35]
        out.append(task(f"sla-{i}","support","Return sorted breached_ids, open_count, closed_count.",rows,"Only open tickets older than 35 minutes breach SLA. Count exact states.",{"breached_ids":sorted(r["id"] for r in breach),"open_count":sum(r["state"]=="open" for r in rows),"closed_count":sum(r["state"]=="closed" for r in rows)}))
        rows=[{"id":f"E{j}","cents":100*(j+i),"category":["travel","food","other"][(j+i)%3]} for j in range(1,5)]
        accr=[r for r in rows if r["category"] in ("travel","food") and r["cents"]<=500]
        out.append(task(f"expense-{i}","expense","Return approved_total, sorted approved_ids, rejected_count.",rows,"Reimburse travel or food only, at most 500 cents per row.",{"approved_total":sum(r["cents"] for r in accr),"approved_ids":sorted(r["id"] for r in accr),"rejected_count":len(rows)-len(accr)}))
        rows=[{"id":f"R{j}","email":f"user{(j+i)%3}@example.invalid","active":(j+i)%4!=0} for j in range(1,6)]
        seen=set(); keep=[]
        for r in rows:
            if r["active"] and r["email"] not in seen: keep.append(r["id"]);seen.add(r["email"])
        out.append(task(f"dedup-{i}","data-cleaning","Return kept_ids in input order, unique_active, dropped_count.",rows,"Ignore inactive rows. For repeated active email, retain only its first active row.",{"kept_ids":keep,"unique_active":len(keep),"dropped_count":len(rows)-len(keep)}))
        rows=[{"job":f"J{j}","state":["success","failed","running"][(i+j)%3],"retry":(i+j)%2} for j in range(1,6)]
        retry=[r["job"] for r in rows if r["state"]=="failed" and r["retry"]==0]
        out.append(task(f"retry-{i}","automation","Return sorted retry_jobs, success_count, failed_count.",rows,"Retry failed jobs only if retry equals zero. Count all successful and failed jobs regardless of retry.",{"retry_jobs":sorted(retry),"success_count":sum(r["state"]=="success" for r in rows),"failed_count":sum(r["state"]=="failed" for r in rows)}))
        rows=[{"name":f"D{j}","risk":["low","high","medium"][(i+j)%3],"approved":(i+j)%2==0} for j in range(1,5)]
        allowed=[r["name"] for r in rows if r["approved"] and r["risk"]!="high"]
        out.append(task(f"access-{i}","access-review","Return sorted allowed, sorted denied, allowed_count.",rows,"Allow approved low or medium risk requests. Deny all other requests.",{"allowed":sorted(allowed),"denied":sorted(r["name"] for r in rows if r["name"] not in allowed),"allowed_count":len(allowed)}))
        rows=[{"id":f"M{j}","locale":["en","zh","ja"][(i+j)%3],"ready":(i+j)%4!=0} for j in range(1,6)]
        publish=[r["id"] for r in rows if r["ready"] and r["locale"] in ("en","zh")]
        out.append(task(f"publish-{i}","content-ops","Return sorted publish_ids, blocked_count, ready_count.",rows,"Publish ready en/zh records only. Block all others. ready_count counts all ready records.",{"publish_ids":sorted(publish),"blocked_count":len(rows)-len(publish),"ready_count":sum(r["ready"] for r in rows)}))
    assert len(out)==50 and len({t["id"] for t in out})==50 and set(Counter(t["family"] for t in out).values())=={5}
    return out

def build():
    tasks=make_tasks()
    w.pack(tasks,ROOT/"runs/tasks50","50 synthetic fixtures, 10 families x 5; descriptive benchmark, not held-out generalization.")
    p=ROOT/"assets/tasks-v2.jsonl"; p.parent.mkdir(exist_ok=True); p.write_text("".join(w.canonical(t)+"\n" for t in tasks))
    w.dump(ROOT/"assets/manifest-v2.json",{"schema":1,"count":50,"families":dict(Counter(t["family"] for t in tasks)),"sha256":w.digest(tasks),"tasks":[{"id":t["id"],"sha256":w.digest(t)} for t in tasks]})
    print(p,flush=True)

def observed(trace,work,action,raw="",usage=None,actor="harness"):
    before=work.state(); obs=work.execute(action)
    trace.add("turn",{"raw":raw,"action":action,"observation":obs,"before":before,"after":work.state(),"usage":usage or {},"actor":actor})
    return obs

def messages(task,files,skill):
    return [{"role":"system","content":SYSTEM+("\n"+skill if skill else "")},{"role":"user","content":task["prompt"]+"\nFILES:\n"+"\n".join(n+": "+v for n,v in files.items())}]

def call(endpoint,model,msg,seed):
    payload={"model":model,"messages":msg,"temperature":0,"max_tokens":160,"seed":seed,"stream":False,"response_format":{"type":"json_object"}}
    start=time.perf_counter()
    with urlopen(Request(endpoint.rstrip("/")+"/chat/completions",data=w.canonical(payload).encode(),headers={"Content-Type":"application/json"},method="POST"),timeout=240) as r:
        response=json.load(r)
    elapsed=time.perf_counter()-start
    raw=response["choices"][0]["message"]["content"]; u=response.get("usage",{})
    return raw,{"prompt_tokens":u.get("prompt_tokens"),"completion_tokens":u.get("completion_tokens"),"latency_s":elapsed,"cost_usd":None,"reported_model":response.get("model"),"finish_reason":response["choices"][0].get("finish_reason")}

def evaluate_one(task,model,condition,endpoint,output,seed=42,full_skill=None):
    run=Path(output)/model/condition/task["id"]
    if (run/"result.json").exists():
        result=w.load(run/"result.json"); w.replay(task,run/"trace.jsonl")
        if result["status"]!="provider_error": return result
        import shutil
        shutil.rmtree(run)
    elif run.exists():
        import shutil
        shutil.rmtree(run)
    run.mkdir(parents=True); work=w.Workspace(task,run/"workspace")
    skill=COMPACT if condition=="compact" else (full_skill or "" if condition=="full" else "")
    if condition=="full" and not skill: raise ValueError("full Skill must be pinned and installed")
    header={"schema":1,"version":"0.2.0","task_id":task["id"],"task_sha256":w.digest(task),"family":task["family"],"initial_state":work.state(),"backend":"openai","model_label":model,"model_id":w.MODELS[model],"model_revision":REV[model],"skill_enabled":bool(skill),"skill_sha256":w.digest(skill) if skill else None,"skill_origin":("skillhub:global/completion-evidence-check@20261026.072319" if condition=="full" else "local:optimized-evidence-check/v1") if skill else None,"condition":condition,"seed":seed,"temperature":0,"protocol":"snapshot-json-v1","max_completion_tokens_per_turn":160}
    trace=w.Trace(run/"trace.jsonl",header); start=time.perf_counter(); turns=0; usage={}; finished=False; status="provider_error"
    try:
        files={}
        for name in sorted(task["files"]):
            files[name]=observed(trace,work,{"tool":"read","path":name})["content"]; turns+=1
        try: raw,usage=call(endpoint,w.MODELS[model],messages(task,files,skill),seed)
        except Exception as exc:
            trace.add("provider_error",{"error_type":type(exc).__name__,"state":work.state()})
        else:
            try:
                value=json.loads(raw,parse_constant=w.reject_constant)
                if not isinstance(value,dict): raise ValueError("not object")
                payload=w.canonical(value)
            except (ValueError,TypeError): payload=raw if isinstance(raw,str) else ""
            observed(trace,work,{"tool":"write","path":"result.json","content":payload},raw,usage,"model-output/harness-write");turns+=1
            observed(trace,work,{"tool":"finish"});turns+=1;finished=True;status="finished"
        grade=work.grade(); result={"header":header,"status":status,"finished":finished,"grade":grade,"success":finished and grade["passed"],"turns":turns,"prompt_tokens":usage.get("prompt_tokens"),"completion_tokens":usage.get("completion_tokens"),"inference_latency_s":usage.get("latency_s"),"cost_usd":None,"wall_seconds":time.perf_counter()-start,"final_state":work.state()}
        trace.add("final",result);w.dump(run/"result.json",result)
    finally: trace.close()
    w.replay(task,run/"trace.jsonl")
    return result

def evaluate(args):
    tasks=make_tasks(); full_skill=None
    if args.full_skill_sample:
        import hashlib
        lock=w.load(ROOT/"skillhub.lock.json"); raw=Path(args.full_skill_sample).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=lock["sha256"]: raise ValueError("Skill lock mismatch")
        full_skill=raw.decode("utf-8"); tasks=list({t["family"]:t for t in reversed(tasks)}.values()); worklist=[(t,"full") for t in tasks]
    else: worklist=[(t,c) for t in tasks for c in ("off","compact")]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures={ex.submit(evaluate_one,t,args.model,c,args.endpoint,args.output,42,full_skill): (t["id"],c) for t,c in worklist}
        for i,fut in enumerate(concurrent.futures.as_completed(futures),1):
            r=fut.result(); print(f"{args.model} {i}/{len(worklist)} {r['header']['task_id']} {r['header']['condition']} score={r['grade']['score']:.2f} status={r['status']} tokens={r['completion_tokens']}",flush=True)

def summarize(output,dest):
    tasks={t["id"]:t for t in make_tasks()}; rows=[]; trace_records=[]
    for p in sorted(Path(output).rglob("result.json")):
        if not (p.parent/"trace.jsonl").exists():continue
        r=w.load(p);h=r["header"];w.replay(tasks[h["task_id"]],p.parent/"trace.jsonl");rows.append(r)
        trace_records.append({"task_id":h["task_id"],"model":h["model_label"],"condition":h["condition"],"trace":[json.loads(l) for l in (p.parent/"trace.jsonl").read_text().splitlines()]})
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True)
    groups=w.report(rows);counts=Counter((r["header"]["model_label"],r["header"]["condition"],r["header"]["task_id"]) for r in rows)
    unique=len(counts)==len(rows); complete=unique and len(rows)==200 and all(r["status"]!="provider_error" and r["prompt_tokens"] is not None and r["completion_tokens"] is not None for r in rows)
    w.dump(dest/"summary.json",{"protocol":"snapshot-json-v1","expected_runs":200,"observed_runs":len(rows),"replay_verified":len(rows),"complete":complete,"unique":unique,"groups":groups})
    for m in ("1.7B","4B"):
        for c in ("off","compact"):
            selected=[r for r in trace_records if r["model"]==m and r["condition"]==c]
            (dest/f"{m}-{c}.jsonl").write_text("".join(w.canonical(r)+"\n" for r in selected))
    print(w.canonical({"observed":len(rows),"complete":complete,"groups":groups}),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();s=p.add_subparsers(dest="command",required=True)
    s.add_parser("build");e=s.add_parser("eval");e.add_argument("--model",choices=w.MODELS,required=True);e.add_argument("--endpoint",default="http://127.0.0.1:18080/v1");e.add_argument("--output",default="runs/bench50");e.add_argument("--workers",type=int,default=4);e.add_argument("--full-skill-sample",help="locked original Skill file, first task per family; separate output")
    r=s.add_parser("report");r.add_argument("--output",default="runs/bench50");r.add_argument("--dest",default="evidence/bench50")
    a=p.parse_args()
    if a.command=="build":build()
    elif a.command=="eval":evaluate(a)
    else:summarize(a.output,a.dest)
