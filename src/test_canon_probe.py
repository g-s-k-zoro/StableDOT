import json, subprocess

s = """digraph G {
  rankdir=LR;
  a -> b; a -> c; b -> d; c -> d;
  {rank=same; c; b;}
  c -> b [style=invis, minlen=0];
}"""
j = json.loads(subprocess.check_output(["/home/avalopizzaro/.local/gv12/bin/dot", "-Tjson"], input=s, text=True))
print("rankdir in json:", j.get("rankdir"))
for o in j["objects"]:
    print(o["name"], o.get("pos"))
