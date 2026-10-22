// Read-only timing of the 1200-page prepare request on an isolated test server (port 8803).
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const root = process.argv[2];
const port = 8803, base = "http://127.0.0.1:" + port, temp = mkdtempSync(join(tmpdir(), "prepare-breakdown-"));
const env = { ...process.env, BOOK_STUDY_TEST_PORT: String(port), TMPDIR: temp };
delete env.ANTHROPIC_API_KEY; delete env.OPENAI_API_KEY;
const server = spawn(join(root, ".venv", "bin", "python"), ["tests/test_server.py"], { cwd: join(root, "frontend"), env, stdio: "ignore" });
try {
  for (let i = 0; i < 150; i++) { try { if ((await (await fetch(base + "/api/health")).json()).status === "ok") break; } catch {} await new Promise((r) => setTimeout(r, 200)); }
  const bytes = Buffer.from(await (await fetch(base + "/test-fixture-1200.pdf")).arrayBuffer());
  console.log("PDF_BYTES " + bytes.length);
  for (let run = 1; run <= 2; run++) {
    const pdf = Buffer.concat([bytes, Buffer.from("\n%breakdown-" + run + "-" + Date.now() + "\n")]);
    const form = new FormData();
    form.append("file", new Blob([pdf], { type: "application/pdf" }), "breakdown.pdf");
    const t0 = Date.now();
    const prepared = await (await fetch(base + "/api/books/prepare", { method: "POST", body: form })).json();
    const prepareMs = Date.now() - t0;
    const t1 = Date.now();
    await fetch(base + "/api/books/prepare/" + prepared.token + "/estimate");
    const estimateMs = Date.now() - t1;
    console.log("RUN " + run + " prepare_request_ms=" + prepareMs + " estimate_request_ms=" + estimateMs + " pages=" + prepared.page_count);
  }
} finally { server.kill("SIGTERM"); }
