import os, shutil, subprocess

for cmd in ["gh", "git", "node", "npm", "npx", "ollama", "micromamba"]:
    p = shutil.which(cmd) or shutil.which(cmd, path=os.path.expanduser("~/.local/bin"))
    print(f"{cmd}: {p}")

for cmd, args in [("node", ["--version"]), ("npm", ["--version"]), ("gh", ["auth", "status"]), ("ollama", ["list"])]:
    p = shutil.which(cmd)
    if p:
        r = subprocess.run([p] + args, capture_output=True, text=True, timeout=5)
        print(f"--- {cmd} {' '.join(args)} (rc={r.returncode}) ---")
        print((r.stdout + r.stderr).strip()[:400])

keys = ["OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "GITHUB_TOKEN", "GH_TOKEN", "OPENROUTER_API_KEY", "GROQ_API_KEY", "HF_TOKEN"]
print("Env keys present:", {k: bool(os.environ.get(k)) for k in keys})

dot14 = "/home/avalopizzaro/.local/gv12/bin/dot"
r = subprocess.run([dot14, "-Tcanon"], input="digraph G { /* c */ a -> b -> c [color=red]; }\n", text=True, capture_output=True, timeout=5)
print("--- dot -Tcanon ---")
print(r.stdout.strip())
