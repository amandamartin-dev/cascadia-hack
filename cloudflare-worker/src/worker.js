const BOX_API_BASE = "https://api.box.com/2.0";
const BOX_OAUTH_TOKEN_URL = "https://api.box.com/oauth2/token";
const DEFAULT_LIMIT = 3;
const DEFAULT_DOWNLOAD_TOP_N = 1;
const MAX_RESULT_CHARS = 6500;
const TOKEN_REFRESH_SKEW_MS = 60_000;

let cachedBoxToken = null;

export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return jsonResponse({ ok: true, service: "sage-vapi-knowledge" }, 200);
    }

    try {
      if (!authorized(request, env)) {
        return vapiResponse({
          results: [errorResult("unauthorized", "Unauthorized tool request.")],
        });
      }

      const body = await request.json();
      const message = body.message || {};
      const toolCalls = message.toolCallList || message.toolCalls || [];

      if (!Array.isArray(toolCalls) || toolCalls.length === 0) {
        return vapiResponse({
          results: [errorResult("missing-tool-call", "No tool call was provided.")],
        });
      }

      const results = [];
      for (const toolCall of toolCalls) {
        const toolCallId = String(toolCall.id || "missing-tool-call-id");
        const query = queryFromToolCall(toolCall, body);

        if (!query) {
          results.push({
            toolCallId,
            error: "Missing query argument for Vapi knowledge search.",
          });
          continue;
        }

        results.push({
          toolCallId,
          result: await resultForVapi(String(query), env),
        });
      }

      return vapiResponse({ results });
    } catch (error) {
      return vapiResponse({
        results: [errorResult("handler-error", `${error.name || "Error"}: ${error.message || error}`)],
      });
    }
  },
};

export async function resultForVapi(query, env) {
  try {
    const result = await retrieve(query, env);
    if (!result.found) {
      return (
        "No matching Vapi corpus content was found. Tell the caller you do not " +
        "have that in the indexed corpus and suggest the Vapi docs or Vapi Discord."
      );
    }

    return singleLine(result.answerContext);
  } catch (error) {
    return singleLine(
      `I could not retrieve the Vapi corpus right now. Retrieval error: ${error.name || "Error"}: ${
        error.message || error
      }`,
    );
  }
}

export async function retrieve(query, env) {
  const started = performance.now();
  const cleanQuery = singleLine(query);
  if (!cleanQuery) {
    throw new Error("Missing query.");
  }
  const searchQuery = searchQueryFor(cleanQuery);

  const token = await boxAccessToken(env);
  const folderId = env.BOX_CORPUS_FOLDER_ID || env.BOX_FOLDER_ID || "";
  const limit = parseInt(env.BOX_SEARCH_LIMIT || `${DEFAULT_LIMIT}`, 10);
  const downloadTopN = parseInt(env.BOX_DOWNLOAD_TOP_N || `${DEFAULT_DOWNLOAD_TOP_N}`, 10);
  const effectiveDownloadTopN = searchQuery === cleanQuery ? downloadTopN : Math.max(downloadTopN, 3);

  const searchStarted = performance.now();
  const entries = await boxSearch(token, searchQuery, folderId, limit);
  const searchMs = elapsedMs(searchStarted);

  const files = [];
  const contentParts = [];
  const downloadStarted = performance.now();

  for (const entry of entries.slice(0, effectiveDownloadTopN)) {
    const fileId = entry.id;
    if (!fileId) continue;

    const text = singleLine(await downloadFileText(token, String(fileId)));
    if (!text) continue;

    const name = String(entry.name || "untitled");
    const sharedLink = entry.shared_link || {};
    const webUrl = String(entry.web_url || sharedLink.url || "");
    files.push({
      id: fileId,
      name,
      url: webUrl,
      size: entry.size,
      modified_at: entry.modified_at,
    });

    let source = `Source file: ${name}.`;
    if (webUrl) source += ` Box URL: ${webUrl}.`;
    contentParts.push(`${source} Content: ${text}`);
  }

  const downloadMs = elapsedMs(downloadStarted);
  const elapsed = elapsedMs(started);

  if (contentParts.length === 0) {
    return {
      query: cleanQuery,
      answerContext: "No matching Vapi corpus content was found.",
      found: false,
      elapsedMs: elapsed,
      searchMs,
      downloadMs,
      files: [],
    };
  }

  return {
    query: cleanQuery,
    searchQuery,
    answerContext: contentParts.join(" ").slice(0, MAX_RESULT_CHARS),
    found: true,
    elapsedMs: elapsed,
    searchMs,
    downloadMs,
    files,
  };
}

function searchQueryFor(query) {
  const normalized = singleLine(query).toLowerCase();
  const asksSetup = /\b(set up|setup|create|build|start|get started|new)\b/.test(normalized);
  const asksVoiceAgent = /\b(voice agent|voice assistant|assistant)\b/.test(normalized);
  const asksVapi = /\bvapi\b/.test(normalized);

  if (asksSetup && asksVoiceAgent && asksVapi) {
    return "create your first voice assistant phone";
  }

  return query;
}

async function boxSearch(token, query, folderId, limit) {
  const params = new URLSearchParams({
    query,
    type: "file",
    file_extensions: "txt",
    content_types: "name,description,file_content",
    sort: "relevance",
    limit: String(Math.min(Math.max(limit || DEFAULT_LIMIT, 1), 10)),
    fields: "id,type,name,size,modified_at,web_url,shared_link,path_collection",
  });
  if (folderId) params.set("ancestor_folder_ids", folderId);

  const data = await boxJson(`${BOX_API_BASE}/search?${params}`, token);
  return Array.isArray(data.entries) ? data.entries : [];
}

async function boxAccessToken(env) {
  const clientId = env.BOX_CLIENT_ID || requiredEnv(env, "BOX_ACCESS_TOKEN");
  const clientSecret = env.BOX_CLIENT_SECRET || requiredEnv(env, "BOX_SECRET");
  const subjectType = env.BOX_SUBJECT_TYPE || "enterprise";
  const subjectId = boxSubjectId(env, subjectType);
  const now = Date.now();

  if (
    cachedBoxToken &&
    cachedBoxToken.clientId === clientId &&
    cachedBoxToken.subjectType === subjectType &&
    cachedBoxToken.subjectId === subjectId &&
    cachedBoxToken.expiresAt > now + TOKEN_REFRESH_SKEW_MS
  ) {
    return cachedBoxToken.accessToken;
  }

  const body = new URLSearchParams({
    grant_type: "client_credentials",
    client_id: clientId,
    client_secret: clientSecret,
    box_subject_type: subjectType,
    box_subject_id: subjectId,
  });

  const response = await fetch(BOX_OAUTH_TOKEN_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
      Accept: "application/json",
    },
    body,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok || !data.access_token) {
    throw new Error(`Box token request failed: HTTP ${response.status} ${JSON.stringify(data)}`);
  }

  cachedBoxToken = {
    clientId,
    subjectType,
    subjectId,
    accessToken: String(data.access_token),
    expiresAt: now + Math.max(Number(data.expires_in || 0) * 1000, TOKEN_REFRESH_SKEW_MS),
  };
  return cachedBoxToken.accessToken;
}

function boxSubjectId(env, subjectType) {
  if (subjectType === "user") return env.BOX_USER_ID || requiredEnv(env, "BOX_SUBJECT_ID");
  if (subjectType === "enterprise") return env.BOX_SUBJECT_ID || requiredEnv(env, "BOX_ENTERPRISE_ID");
  throw new Error("BOX_SUBJECT_TYPE must be 'enterprise' or 'user'.");
}

async function downloadFileText(token, fileId) {
  const response = await fetch(`${BOX_API_BASE}/files/${encodeURIComponent(fileId)}/content`, {
    headers: { Authorization: `Bearer ${token}` },
  });

  if (!response.ok) {
    throw new Error(`Box download failed for file ${fileId}: HTTP ${response.status} ${await response.text()}`);
  }

  const text = await response.text();
  return text.slice(0, MAX_RESULT_CHARS + 2048);
}

async function boxJson(url, token) {
  const response = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(`Box request failed: HTTP ${response.status} ${await response.text()}`);
  }

  return response.json();
}

function authorized(request, env) {
  const expected = env.VAPI_WEBHOOK_SECRET;
  if (!expected) return true;

  const auth = request.headers.get("authorization") || "";
  const received =
    request.headers.get("x-vapi-secret") ||
    request.headers.get("x-vapi-server-secret") ||
    auth.replace(/^Bearer\s+/i, "").trim();
  return received === expected;
}

function queryFromToolCall(toolCall, body) {
  const candidates = [
    toolCall.arguments,
    toolCall.parameters,
    toolCall.input,
    toolCall.function?.arguments,
    toolCall.function?.parameters,
    toolCall.functionCall?.arguments,
    toolCall.functionCall?.parameters,
    toolCall.toolCall?.arguments,
    toolCall.toolCall?.function?.arguments,
  ];

  for (const candidate of candidates) {
    const parsed = parseMaybeJson(candidate);
    const query = queryFromArguments(parsed);
    if (query) return query;
  }

  return lastUserMessage(body);
}

function parseMaybeJson(value) {
  if (value === null || value === undefined) return {};
  if (typeof value === "object") return value;
  if (typeof value !== "string") return {};

  const trimmed = value.trim();
  if (!trimmed) return {};

  if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return { query: trimmed };
    }
  }

  return { query: trimmed };
}

function queryFromArguments(args) {
  if (typeof args === "string") return singleLine(args);
  if (!args || typeof args !== "object") return "";

  const direct = args.query || args.question || args.q || args.search || args.text;
  if (direct) return singleLine(direct);

  const nested = args.input || args.arguments || args.parameters;
  if (nested) return queryFromArguments(parseMaybeJson(nested));

  return "";
}

function lastUserMessage(body) {
  const messages = body.message?.messages || body.messages || body.call?.messages || [];
  if (!Array.isArray(messages)) return "";

  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index];
    const role = message?.role || message?.type;
    const content = message?.content || message?.message || message?.text || message?.transcript;
    if (role === "user" && content) return singleLine(content);
  }

  return "";
}

function errorResult(toolCallId, message) {
  return { toolCallId, error: singleLine(message) };
}

function vapiResponse(payload) {
  return jsonResponse(payload, 200);
}

function jsonResponse(payload, status) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function requiredEnv(env, name) {
  const value = env[name];
  if (!value) throw new Error(`Set ${name} before running retrieval.`);
  return value;
}

function singleLine(value) {
  return String(value || "").replace(/\s+/g, " ").trim();
}

function elapsedMs(started) {
  return Math.round(performance.now() - started);
}
