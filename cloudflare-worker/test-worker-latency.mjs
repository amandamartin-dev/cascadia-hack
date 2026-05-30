import worker from "./src/worker.js";

const query = process.argv[2] || "how do I configure transcriber fallback";
const runs = Number.parseInt(process.argv[3] || "5", 10);

const env = {
  BOX_CLIENT_ID: process.env.BOX_CLIENT_ID,
  BOX_CLIENT_SECRET: process.env.BOX_CLIENT_SECRET,
  BOX_USER_ID: process.env.BOX_USER_ID,
  BOX_ACCESS_TOKEN: process.env.BOX_ACCESS_TOKEN,
  BOX_SECRET: process.env.BOX_SECRET,
  BOX_ENTERPRISE_ID: process.env.BOX_ENTERPRISE_ID,
  BOX_SUBJECT_ID: process.env.BOX_SUBJECT_ID,
  BOX_SUBJECT_TYPE: process.env.BOX_SUBJECT_TYPE || "enterprise",
  BOX_CORPUS_FOLDER_ID: process.env.BOX_CORPUS_FOLDER_ID,
  BOX_FOLDER_ID: process.env.BOX_FOLDER_ID,
  BOX_SEARCH_LIMIT: process.env.BOX_SEARCH_LIMIT || "3",
  BOX_DOWNLOAD_TOP_N: process.env.BOX_DOWNLOAD_TOP_N || "1",
  VAPI_WEBHOOK_SECRET: process.env.VAPI_WEBHOOK_SECRET || "",
};

const timings = [];

for (let index = 0; index < runs; index += 1) {
  const started = performance.now();
  const response = await worker.fetch(
    new Request("http://localhost/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: {
          type: "tool-calls",
          toolCallList: [
            {
              id: `call_test_${index + 1}`,
              name: "search_vapi_knowledge",
              arguments: { query },
            },
          ],
        },
      }),
    }),
    env,
  );
  const elapsed = Math.round(performance.now() - started);
  timings.push(elapsed);
  const body = await response.json();
  const result = body.results?.[0]?.result || body.results?.[0]?.error || "";
  const sourceMatch = result.match(/Source file: ([^.]+\.txt)\./);
  console.log(`${index + 1}: total=${elapsed}ms top=${sourceMatch?.[1] || "(none)"}`);
}

const sorted = [...timings].sort((a, b) => a - b);
const median = sorted[Math.floor(sorted.length / 2)];
console.log(
  `summary: min=${sorted[0]}ms median=${median}ms max=${sorted[sorted.length - 1]}ms target_under_1500ms=${
    sorted[sorted.length - 1] < 1500
  }`,
);
