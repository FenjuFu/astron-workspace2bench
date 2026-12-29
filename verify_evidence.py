"""Verify public packed traces offline, including answer scoring and run matrix."""
import argparse, gzip, json, tempfile
from pathlib import Path
import bench50 as b
import workspace2bench as w

def verify(directory,require_complete=True):
    tasks={t["id"]:t for t in b.make_tasks()}; seen=set()
    rows=[]
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/"trace.jsonl"
        for file in sorted(set(Path(directory).glob("*.jsonl")) | set(Path(directory).glob("*.jsonl.gz"))):
            if file.name.startswith("dataflow-selected"): continue
            # Prefer canonical gzip packs when both raw and compressed versions exist.
            if file.suffix==".jsonl" and Path(str(file)+".gz").exists(): continue
            raw=gzip.decompress(file.read_bytes()).decode() if file.suffix==".gz" else file.read_text()
            for line in raw.splitlines():
                record=json.loads(line)
                if "trace" not in record:continue
                path.write_text("".join(w.canonical(r)+"\n" for r in record["trace"]))
                h=record["trace"][0]["payload"];r=record["trace"][-1]["payload"]
                key=(h["model_label"],h["condition"],h["task_id"])
                if key in seen or record["task_id"]!=key[2] or record["model"]!=key[0] or record["condition"]!=key[1]:raise ValueError("invalid or duplicate record")
                seen.add(key)
                w.replay(tasks[key[2]],path);rows.append(r)
    expected={(m,c,t) for m in w.MODELS for c in ("off","compact") for t in tasks}
    primary=[r for r in rows if r["header"]["condition"] in ("off","compact")]
    primary_keys={k for k in seen if k[1] in ("off","compact")}
    complete=primary_keys==expected and all(r["status"]=="finished" and r["prompt_tokens"] is not None and r["completion_tokens"] is not None for r in primary)
    if require_complete and not complete:raise ValueError("incomplete matrix")
    return {"replay_verified":len(rows),"primary_complete":complete,"primary_runs":len(primary),"groups":w.report(primary)}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--dir",default="evidence/bench50");p.add_argument("--allow-partial",action="store_true");a=p.parse_args()
    print(w.canonical(verify(a.dir,not a.allow_partial)))
