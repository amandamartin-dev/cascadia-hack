import worker from "./src/worker.js";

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

const payload = {
  message: {
    type: "tool-calls",
    toolCallList: [
      {
        id: "call_test_123",
        name: "search_vapi_knowledge",
        arguments: {
          query: process.argv.slice(2).join(" ") || "how do I configure transcriber fallback",
        },
      },
    ],
  },
};

const response = await worker.fetch(
  new Request("http://localhost/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }),
  env,
);

console.log(response.status);
console.log(JSON.stringify(await response.json(), null, 2));
