import { randomUUID } from "node:crypto";
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

const MAX_BODY_BYTES = 16 * 1024;

function writeJson(response, statusCode, payload) {
  response.writeHead(statusCode, { "content-type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(payload));
}

async function readJson(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) {
      throw new Error("PAYLOAD_TOO_LARGE");
    }
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function rejected(code, message) {
  return { status: "REJECTED", code, message };
}

export function createProviderServer() {
  return createServer(async (request, response) => {
    if (request.method === "GET" && request.url === "/health") {
      writeJson(response, 200, { status: "ok" });
      return;
    }

    if (request.method !== "POST" || request.url !== "/provider/v1/execute") {
      writeJson(response, 404, { message: "Not found" });
      return;
    }

    let body;
    try {
      body = await readJson(request);
    } catch {
      writeJson(response, 400, rejected("INVALID_REQUEST", "The request body is not valid JSON."));
      return;
    }

    if (
      typeof body.accountId !== "string" ||
      body.accountId.length === 0 ||
      typeof body.amount !== "number" ||
      !Number.isFinite(body.amount) ||
      body.amount <= 0 ||
      body.currency !== "MXN"
    ) {
      writeJson(
        response,
        400,
        rejected("INVALID_REQUEST", "accountId, amount and MXN currency are required."),
      );
      return;
    }

    if (body.accountId === "acc-timeout") {
      const delay = Number.parseInt(process.env.TIMEOUT_DELAY_MS ?? "5000", 10);
      await new Promise((resolve) => setTimeout(resolve, delay));
    }

    if (body.accountId === "acc-insufficient") {
      writeJson(
        response,
        422,
        rejected(
          "INSUFFICIENT_FUNDS",
          "The account does not have enough balance to complete the transaction",
        ),
      );
      return;
    }

    if (body.accountId === "acc-provider-error") {
      writeJson(
        response,
        500,
        rejected("PROVIDER_ERROR", "The provider could not execute the transaction"),
      );
      return;
    }

    writeJson(response, 200, {
      transactionId: `txn-${randomUUID()}`,
      status: "APPROVED",
      balance: Number(Math.max(0, 25000 - body.amount).toFixed(2)),
      executedAt: new Date().toISOString(),
    });
  });
}

const isEntryPoint =
  process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href;

if (isEntryPoint) {
  const port = Number.parseInt(process.env.PORT ?? "3001", 10);
  createProviderServer().listen(port, "0.0.0.0", () => {
    console.log(`Provider mock listening on port ${port}`);
  });
}
