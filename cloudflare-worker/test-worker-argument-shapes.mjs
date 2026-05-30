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

const shapes = [
  {
    name: "arguments object",
    toolCall: {
      id: "call_args_object",
      arguments: { query: "how do I configure transcriber fallback" },
    },
  },
  {
    name: "function arguments json",
    toolCall: {
      id: "call_function_json",
      function: {
        name: "search_vapi_knowledge",
        arguments: JSON.stringify({ query: "how do I configure transcriber fallback" }),
      },
    },
  },
  {
    name: "functionCall parameters",
    toolCall: {
      id: "call_function_call_parameters",
      functionCall: {
        name: "search_vapi_knowledge",
        parameters: { query: "how do I configure transcriber fallback" },
      },
    },
  },
];

for (const shape of shapes) {
  const response = await worker.fetch(
    new Request("http://localhost/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: {
          type: "tool-calls",
          toolCallList: [shape.toolCall],
        },
      }),
    }),
    env,
  );
  const body = await response.json();
  const result = body.results?.[0]?.result || body.results?.[0]?.error || "";
  console.log(`${shape.name}: ${result.slice(0, 120)}`);
}
