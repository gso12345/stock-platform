/**
 * 서버 주소에 섞여 든 빈칸 — 실시간 연결 주소가 https 로 남아, 조금 오래된 브라우저에서 대시보드와 종목 화면이
 * 통째로 '화면을 그리지 못했어요' 가 됐다(안드로이드 13 의 앱 속 화면에서 찾음).
 */
import { describe, it, expect } from "vitest";
import { 실시간주소, 주소다듬기 } from "@/utils/serverUrl";
import { API미리연결 } from "@/utils/apiPreconnect";

describe("서버 주소", () => {
  it("앞뒤 빈칸과 끝의 / 를 떼어 낸다", () => {
    for (const 적힌것 of ["https://api.example.com", " https://api.example.com", "https://api.example.com \n", "https://api.example.com/", "\thttps://api.example.com// "])
      expect(주소다듬기(적힌것)).toBe("https://api.example.com");
  });

  it("안 적었으면 빈 글 — 같은 주소의 /api 를 쓴다", () => {
    expect(주소다듬기(undefined)).toBe("");
    expect(주소다듬기("  ")).toBe("");
  });

  it("실시간 연결은 언제나 ws·wss 로 시작한다", () => {
    expect(실시간주소(주소다듬기(" https://api.example.com"))).toBe("wss://api.example.com");
    expect(실시간주소(주소다듬기("HTTPS://api.example.com"))).toBe("wss://api.example.com");
    expect(실시간주소("http://localhost:8001")).toBe("ws://localhost:8001");
    expect(실시간주소("")).toBe("ws://localhost:8000");
  });

  it("미리 연결하는 태그도 빈칸에 걸리지 않는다", () => {
    expect(API미리연결(" https://api.example.com")).toContain('href="https://api.example.com"');
  });
});
