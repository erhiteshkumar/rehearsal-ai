import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { expect, test } from "@playwright/test";
import { NextRequest } from "next/server";
import { GET, POST } from "../../apps/web/src/app/api/[...path]/route";

const LIMIT = 10 * 1024 * 1024;
const URL_UNDER_TEST = "http://localhost:3000/api/example";

let server: Server;
let calls: number;
let handler: (request: IncomingMessage, response: ServerResponse) => void;

test.beforeEach(async () => {
  calls = 0;
  server = createServer((request, response) => {
    calls += 1;
    handler(request, response);
  });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  process.env.API_INTERNAL_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

test.afterEach(async () => {
  delete process.env.API_INTERNAL_URL;
  delete process.env.API_TIMEOUT_MS;
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
});

function echoSize(request: IncomingMessage, response: ServerResponse) {
  let size = 0;
  request.on("data", (chunk: Buffer) => (size += chunk.length));
  request.on("end", () => response.end(String(size)));
}

test("forwards a body at the limit", async () => {
  handler = echoSize;
  const response = await POST(new NextRequest(URL_UNDER_TEST, { method: "POST", body: new Uint8Array(LIMIT) }));
  expect(response.status).toBe(200);
  expect(await response.text()).toBe(String(LIMIT));
});

test("rejects a declared oversized body without calling the API", async () => {
  handler = echoSize;
  const response = await POST(new NextRequest(URL_UNDER_TEST, {
    method: "POST",
    headers: { "content-length": String(LIMIT + 1) },
    body: "x",
  }));
  expect(response.status).toBe(413);
  expect(await response.json()).toEqual({ detail: "Request body too large." });
  expect(calls).toBe(0);
});

test("stops reading an oversized body of unknown length", async () => {
  handler = echoSize;
  const chunk = new Uint8Array(1024 * 1024);
  let sent = 0;
  let cancelled = false;
  const body = new ReadableStream<Uint8Array>({
    pull(controller) {
      sent += chunk.length;
      controller.enqueue(chunk);
      if (sent >= 10 * LIMIT) controller.close();
    },
    cancel() {
      cancelled = true;
    },
  });
  const response = await POST(new NextRequest(URL_UNDER_TEST, { method: "POST", body, duplex: "half" }));
  expect(response.status).toBe(413);
  expect(cancelled).toBe(true);
  expect(sent).toBeLessThan(2 * LIMIT);
  expect(calls).toBe(0);
});

test("returns 504 when the API does not respond in time", async () => {
  process.env.API_TIMEOUT_MS = "100";
  handler = () => {};
  const response = await GET(new NextRequest(URL_UNDER_TEST));
  expect(response.status).toBe(504);
  expect(await response.json()).toEqual({ detail: "Upstream API timed out." });
});

test("does not cut off a response that has started", async () => {
  process.env.API_TIMEOUT_MS = "200";
  handler = (_request, response) => {
    response.write("first ");
    setTimeout(() => response.end("last"), 500);
  };
  const response = await GET(new NextRequest(URL_UNDER_TEST));
  expect(await response.text()).toBe("first last");
});

test("returns 502 when the API is unreachable", async () => {
  process.env.API_INTERNAL_URL = "http://127.0.0.1:1";
  const response = await GET(new NextRequest(URL_UNDER_TEST));
  expect(response.status).toBe(502);
});

test("forwards credentials but not other headers, and keeps every cookie", async () => {
  let received: IncomingMessage["headers"] = {};
  handler = (request, response) => {
    received = request.headers;
    response.setHeader("set-cookie", ["a=1; Path=/", "b=2; Path=/"]);
    response.end("ok");
  };
  const response = await GET(new NextRequest(URL_UNDER_TEST, {
    headers: { authorization: "Bearer test", cookie: "session=1", "x-internal": "no" },
  }));
  expect(received.authorization).toBe("Bearer test");
  expect(received.cookie).toBe("session=1");
  expect(received["x-internal"]).toBeUndefined();
  expect(response.headers.getSetCookie()).toEqual(["a=1; Path=/", "b=2; Path=/"]);
});
