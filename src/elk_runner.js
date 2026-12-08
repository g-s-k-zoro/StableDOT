#!/usr/bin/env node
// Batch / single-graph ELK Layered layout runner using elkjs 0.12.2
const fs = require("fs");
const ELK = require("/home/avalopizzaro/.local/elk/node_modules/elkjs");

async function main() {
  const inputPath = process.argv[2];
  const raw = inputPath ? fs.readFileSync(inputPath, "utf8") : fs.readFileSync(0, "utf8");
  const payload = JSON.parse(raw);
  const elk = new ELK();

  if (Array.isArray(payload)) {
    const out = [];
    for (const item of payload) {
      const t0 = performance.now();
      try {
        const res = await elk.layout(item.graph);
        out.push({ id: item.id, ok: true, ms: performance.now() - t0, graph: res });
      } catch (err) {
        out.push({ id: item.id, ok: false, ms: performance.now() - t0, error: String(err) });
      }
    }
    process.stdout.write(JSON.stringify(out));
  } else {
    const t0 = performance.now();
    const res = await elk.layout(payload);
    process.stdout.write(JSON.stringify({ ok: true, ms: performance.now() - t0, graph: res }));
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
