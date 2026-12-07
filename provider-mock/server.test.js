import assert from "node:assert/strict";
import { after, before, test } from "node:test";

import { createProviderServer } from "./server.js";

const server = createProviderServer();
let baseUrl;

before(async () => {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  baseUrl = `http://127.0.0.1:${address.port}`;
});

after(async () => {
  await new Promise((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
});

test("approves a valid transaction", async () => {
  const response = await fetch(`${baseUrl}/provider/v1/execute`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ accountId: "acc-123456", amount: 1500, currency: "MXN" }),
  });
  const body = await response.json();

  assert.equal(response.status, 200);
  assert.equal(body.status, "APPROVED");
  assert.match(body.transactionId, /^txn-/);
});

test("returns a structured insufficient funds rejection", async () => {
  const response = await fetch(`${baseUrl}/provider/v1/execute`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ accountId: "acc-insufficient", amount: 1500, currency: "MXN" }),
  });
  const body = await response.json();

  assert.equal(response.status, 422);
  assert.deepEqual(body.status, "REJECTED");
  assert.equal(body.code, "INSUFFICIENT_FUNDS");
});

test("rejects an invalid currency", async () => {
  const response = await fetch(`${baseUrl}/provider/v1/execute`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ accountId: "acc-123456", amount: 1500, currency: "USD" }),
  });
  const body = await response.json();

  assert.equal(response.status, 400);
  assert.equal(body.code, "INVALID_REQUEST");
});
