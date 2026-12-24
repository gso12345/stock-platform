/**
 * 서버에 묻는 층 — 진짜 작은 서버를 띄워 오간 것을 그대로 본다.
 *
 * 화면 곳곳이 오류의 모양(response.status · response.data.detail · code · message)을 읽어 사람 말로 바꾼다. 그 모양이
 * 달라지면 '시간이 오래 걸려요' 가 '연결하지 못했어요' 로 바뀌는 식으로 조용히 틀린다.
 */
import { createServer, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { 물음붙이기, 요청, 요청오류 } from "../http";
import { 요청실패말 } from "@/utils/errors";
import { 사람말로 } from "../queryError";

let 서버: Server, 바탕: string;
let 온것: { method?: string; url?: string; headers: IncomingMessage["headers"]; body: string };

beforeAll(async () => {
  서버 = createServer((req, res) => {
    let body = "";
    req.on("data", (c) => { body += c; });
    req.on("end", () => {
      온것 = { method: req.method, url: req.url, headers: req.headers, body };
      const 길 = decodeURI(new URL(req.url!, "http://x").pathname);
      if (길 === "/느림") return;                                   // 답하지 않는다
      if (길 === "/본문느림") { res.writeHead(200); res.write("{"); return; }   // 머리만 보내고 멈춘다
      const [상태, 글] = ({
        "/ok": [200, '{"a":1}'], "/204": [204, ""], "/글": [200, "그냥 글"],
        "/400": [400, '{"detail":"이미 있어요"}'], "/500": [500, "<html>"],
      } as Record<string, [number, string]>)[길] ?? [404, "{}"];
      res.writeHead(상태, { "Content-Type": "application/json" });
      res.end(글);
    });
  });
  await new Promise<void>((r) => 서버.listen(0, "127.0.0.1", r));
  바탕 = `http://127.0.0.1:${(서버.address() as AddressInfo).port}`;
});
afterAll(() => { 서버.closeAllConnections(); 서버.close(); });
beforeEach(() => { 온것 = { headers: {}, body: "" }; });

const 잡기 = (일: Promise<unknown>) => 일.then(() => { throw new Error("실패해야 한다"); }, (e) => e as 요청오류);

describe("보내기", () => {
  it("params 는 빈 값을 빼고 붙인다", async () => {
    const r = await 요청<{ a: number }>("GET", `${바탕}/ok`, {
      params: { q: "삼성 전자&x", 쪽: 0, 켬: false, 없음: undefined, 널: null, 빈글: "" },
    });
    expect(r).toEqual({ data: { a: 1 }, status: 200 });
    expect(Object.fromEntries(new URL(온것.url!, "http://x").searchParams)).toEqual({ q: "삼성 전자&x", 쪽: "0", 켬: "false", 빈글: "" });
    expect(온것.headers["content-type"]).toBeUndefined();        // GET 에 붙이면 브라우저가 사전 확인을 한 번 더 보낸다
    expect(물음붙이기("/a?b=1", { c: 2 })).toBe("/a?b=1&c=2");
    expect(물음붙이기("/a", {})).toBe("/a");
  });

  it("본문은 JSON 으로 — DELETE 도, 본문이 없으면 머리도 없다", async () => {
    await 요청("DELETE", `${바탕}/ok`, { data: { confirm: "탈퇴" }, headers: { Authorization: "Bearer t" } });
    expect(온것).toMatchObject({ method: "DELETE", body: '{"confirm":"탈퇴"}' });
    expect(온것.headers).toMatchObject({ "content-type": "application/json", authorization: "Bearer t" });
    await 요청("POST", `${바탕}/ok`);
    expect(온것).toMatchObject({ method: "POST", body: "" });
    expect(온것.headers["content-type"]).toBeUndefined();
  });

  it("빈 답과 JSON 이 아닌 답도 받는다", async () => {
    expect(await 요청("GET", `${바탕}/204`)).toEqual({ data: "", status: 204 });
    expect((await 요청("GET", `${바탕}/글`)).data).toBe("그냥 글");
  });
});

describe("실패", () => {
  it("서버가 준 까닭을 그대로 담는다", async () => {
    const e = await 잡기(요청("POST", `${바탕}/400`, { data: {} }));
    expect(e).toBeInstanceOf(요청오류);
    expect(e).toMatchObject({ code: "ERR_BAD_REQUEST", response: { status: 400, data: { detail: "이미 있어요" } } });
    expect(요청실패말(e, "기본")).toBe("이미 있어요");
    const 오백 = await 잡기(요청("GET", `${바탕}/500`));
    expect(오백).toMatchObject({ code: "ERR_BAD_RESPONSE", response: { status: 500, data: "<html>" } });
    expect(사람말로(오백)).toContain("서버에 문제");
  });

  it("시간이 넘으면 끊는다 — 머리만 오고 본문이 안 와도", async () => {
    for (const 길 of ["/느림", "/본문느림"]) {
      const e = await 잡기(요청("GET", 바탕 + encodeURI(길), { timeout: 60 }));
      expect(e, 길).toMatchObject({ code: "ECONNABORTED", message: "timeout of 60ms exceeded", response: undefined });
      expect(요청실패말(e, "기본")).toContain("오래 걸려");
    }
  });

  it("닿지 못한 것은 연결 문제로 읽힌다", async () => {
    const e = await 잡기(요청("GET", "http://127.0.0.1:1/x"));
    expect(e).toMatchObject({ code: "ERR_NETWORK", message: "Network Error", response: undefined });
    expect(사람말로(e)).toContain("연결");
  });

  it("부른 쪽이 그만두면 곧바로 끝낸다", async () => {
    const 그만 = new AbortController();
    const 일 = 잡기(요청("GET", 바탕 + encodeURI("/느림"), { signal: 그만.signal, timeout: 5000 }));
    그만.abort();
    expect(await 일).toMatchObject({ code: "ERR_CANCELED" });
    expect(await 잡기(요청("GET", `${바탕}/ok`, { signal: 그만.signal }))).toMatchObject({ code: "ERR_CANCELED" });
  });
});
