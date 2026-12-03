"""Token and time benchmark of one task through a real AI client (Codex CLI) with ONLY the NextraAxisVM MCP server.

  python test/bench_task.py --instance <pid> [--model gpt-6.1-terra] [--reps 1] [--name pavilion] "prompt"

Before each run the bound AxisVM gets a new, empty model (edit {new:true}). The client runs with --ignore-user-config
(no other plugins or MCP servers), so the usage it reports is: the client's own fixed overhead + NextraAxisVM.
A baseline run ("Reply with the word ok.", no tools needed) measures the client overhead per model call. Results go to
test/out/bench-task-<name>.json. Compare with the native AxisVM AI agent's own token_usage events in
%LOCALAPPDATA%/AxisVM-Agent/chats.sqlite3 (see dev/REFACTOR_PLAN.md, phase T).
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from nx import Client  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BRIDGE = os.path.join(ROOT, "bridge", "server", "index.js").replace("\\", "/")


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def codex(prompt, model, mcp=True, instance=None):
    cmd = ["codex", "exec", "--ignore-user-config", "--skip-git-repo-check", "--json", "-m", model,
           "-c", "model_reasoning_effort=medium", "-c", 'approval_policy="never"']
    if mcp:
        cmd += ["-c", 'mcp_servers.nextra-axisvm.command="node"', "-c", 'mcp_servers.nextra-axisvm.args=["%s"]' % BRIDGE,
                "-c", "mcp_servers.nextra-axisvm.tool_timeout_sec=600"]
        if instance:      # bound from the start, as with one open AxisVM (the user's normal case)
            cmd += ["-c", 'mcp_servers.nextra-axisvm.env={NEXTRA_AXISVM_PID="%s",NEXTRA_NO_AUTOLOG="1"}' % instance]
        for t in ("view", "query", "edit", "run", "undo", "memory"):     # what a user does once: "always allow"
            cmd += ["-c", 'mcp_servers.nextra-axisvm.tools.%s.approval_mode="approve"' % t]
    cwd = tempfile.mkdtemp(prefix="nxbench-")
    t = time.time()
    p = subprocess.run(cmd + [prompt], cwd=cwd, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                       shell=os.name == "nt")
    dt = time.time() - t
    ev = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
    use = {"input": 0, "cached": 0, "output": 0, "reasoning": 0}
    calls, answer, errors = [], "", []
    for e in ev:
        if e.get("type") == "turn.completed":
            u = e["usage"]
            use["input"] += u.get("input_tokens", 0)
            use["cached"] += u.get("cached_input_tokens", 0)
            use["output"] += u.get("output_tokens", 0)
            use["reasoning"] += u.get("reasoning_output_tokens", 0)
        it = e.get("item") or {}
        if e.get("type") == "item.completed":
            if it.get("type") == "mcp_tool_call":
                res = json.dumps(it.get("result") or it.get("error") or "")
                calls.append({"tool": it.get("tool"), "args": json.dumps(it.get("arguments"))[:300], "reply_chars": len(res),
                              "status": it.get("status")})
            elif it.get("type") == "agent_message":
                answer = it.get("text", "")
            elif it.get("type") in ("command_execution", "error"):
                errors.append(json.dumps(it)[:300])
    tid = next((e.get("thread_id") for e in ev if e.get("type") == "thread.started"), "")
    req = per_request(tid)
    return {"seconds": round(dt, 1), "usage": use, "requests": req, "calls": calls, "answer": answer, "other_items": errors,
            "stderr_tail": p.stderr[-600:] if p.returncode else ""}


def per_request(thread_id):
    """Per model request input/output from the Codex session file (token_count events): the request count and how the
    context grows call by call, which separates the client's own prompt from what the tools add."""
    import glob
    if not thread_id:
        return []
    files = glob.glob(os.path.join(os.path.expanduser("~"), ".codex", "sessions", "*", "*", "*", "*%s*.jsonl" % thread_id))
    out = []
    for f in files[:1]:
        for line in open(f, encoding="utf-8"):
            if '"token_count"' not in line:
                continue
            info = (json.loads(line).get("payload") or {}).get("info") or {}
            u = info.get("last_token_usage")
            if u:
                out.append({"input": u.get("input_tokens", 0), "cached": u.get("cached_input_tokens", 0),
                            "output": u.get("output_tokens", 0)})
    return out


def main():
    prompt = [a for a in sys.argv[1:] if not a.startswith("--") and sys.argv[sys.argv.index(a) - 1] not in
              ("--instance", "--model", "--reps", "--name")][-1]
    model, reps, name = arg("--model", "gpt-6.1-terra"), int(arg("--reps", "1")), arg("--name", "task")
    out = {"prompt": prompt, "model": model, "client": "codex exec --ignore-user-config", "runs": []}
    out["baseline"] = codex("Reply with the word ok.", model, mcp=False)
    print("baseline: input %(input)d output %(output)d" % out["baseline"]["usage"])
    for i in range(reps):
        # AxisVM names the new model Model.axs in the last folder used (test/out after regress); a leftover file there
        # makes the overwrite guard refuse the AI's analysis, so the runs would not compare. It is only a test file.
        # So: save a 1-line model into a fresh folder first; the new model is then Model.axs in that empty folder.
        run_dir = os.path.join(ROOT, "test", "out", "bench", "%s-%d-%d" % (name, os.getpid(), i + 1))
        os.makedirs(run_dir, exist_ok=True)
        c = Client()
        if arg("--instance"):
            c.call("query", {"instance": arg("--instance"), "scope": "instances"})
        c.call("edit", {"new": True})
        c.call("edit", {"ops": "line 0,0,0 1,0,0"})
        c.call("edit", {"save": os.path.join(run_dir, "start.axs")})
        print("   new:", c.call("edit", {"new": True})[0].replace(chr(10), " "))
        c.close()
        r = codex(prompt, model, instance=arg("--instance"))
        c = Client()
        if arg("--instance"):
            c.call("query", {"instance": arg("--instance"), "scope": "instances"})
        r["model_after"] = c.call("query", {})[0]
        c.close()
        out["runs"].append(r)
        u = r["usage"]
        print("run %d: %.0f s, %d tool calls, input %d (cached %d), output %d (reasoning %d)"
              % (i + 1, r["seconds"], len(r["calls"]), u["input"], u["cached"], u["output"], u["reasoning"]))
        if r["requests"]:
            q = r["requests"]
            print("   %d model requests; context first %d → last %d tokens" % (len(q), q[0]["input"], q[-1]["input"]))
        for cl in r["calls"]:
            print("   %-7s %6d chars  %s" % (cl["tool"], cl["reply_chars"], cl["args"][:110]))
        print("   model:", " · ".join(r["model_after"].splitlines()[1:3]))
    path = os.path.join(ROOT, "test", "out", "bench-task-%s.json" % name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print("written", path)


if __name__ == "__main__":
    main()
