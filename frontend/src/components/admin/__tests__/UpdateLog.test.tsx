/**
 * 관리자 '업데이트 내역' 탭 — 언제 무엇이 바뀌었는지.
 *
 * 사용자: "업데이트한것을 정리해서 관리자 모드 업데이트내역에 올려줘. 업데이트 내역은 만들어줘"
 *
 * 지키는 것
 *   · 자료 — 날짜 형식, 새것이 위, 같은 날이 둘로 갈리지 않음, 종류는 정해진 여섯 가지 안
 *   · 화면 — 최근 몇 번만 먼저, 나머지는 '더 보기', 종류로 거르기, 최신 표시
 *   · 관리자 화면에 탭으로 붙어 있음
 */
import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  업데이트내역, 업데이트종류들, 제목최대폭, type 업데이트,
} from "@/constants/updateLog";
import UpdateLogTab, { 날짜글, 처음보일수 } from "@/components/admin/UpdateLogTab";
import { 관리자원문 } from "./adminSource";

/** n 번의 배포 — 날짜는 하루씩 거슬러 간다 */
function 가짜내역(n: number): 업데이트[] {
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(2026, 11, 20 - i);
    const 날짜 = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return {
      날짜,
      제목: `배포 ${i + 1}`,
      항목: [
        { 종류: "새 기능" as const, 글: `기능 ${i + 1}` },
        ...(i % 3 === 0 ? [{ 종류: "보안" as const, 글: `보안 ${i + 1}` }] : []),
      ],
    };
  });
}

describe("자료", () => {
  it("날짜가 YYYY-MM-DD 이고 실제로 있는 날이다", () => {
    for (const u of 업데이트내역) {
      expect(u.날짜).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      const [y, m, d] = u.날짜.split("-").map(Number);
      const 날 = new Date(y, m - 1, d);
      expect(날.getMonth(), u.날짜).toBe(m - 1);
      expect(날.getDate(), u.날짜).toBe(d);
    }
  });

  it("새것이 위이고 같은 날이 둘로 갈리지 않는다", () => {
    /* 맨 위에 더하는 규칙 — 아래에 붙이면 '최신' 이 엉뚱한 날에 붙는다 */
    for (let i = 1; i < 업데이트내역.length; i++) {
      expect(업데이트내역[i - 1].날짜 > 업데이트내역[i].날짜,
        `${업데이트내역[i - 1].날짜} 다음에 ${업데이트내역[i].날짜}`).toBe(true);
    }
  });

  it("모든 항목이 정해진 종류이고 빈 글이 없다", () => {
    expect(업데이트내역.length).toBeGreaterThan(10);
    for (const u of 업데이트내역) {
      expect(u.제목.trim(), u.날짜).not.toBe("");
      expect(u.항목.length, u.날짜).toBeGreaterThan(0);
      for (const h of u.항목) {
        expect(업데이트종류들).toContain(h.종류);
        expect(h.글.trim().length, `${u.날짜} ${h.종류}`).toBeGreaterThan(5);
      }
    }
  });

  it("제목은 휴대폰 한 줄에 들어온다", () => {
    /* 사용자: "최근 업데이트 내역 제목이 너무 길어" — 그날 바뀐 것을 제목에 다 적어 200자까지 늘어났었다.
       제목은 큰 것 한둘만, 나머지는 항목으로. 한글 1 · 영문과 숫자 0.6 · 빈칸과 가운뎃점 0.35 로 폭을 어림한다 */
    const 폭 = (글: string) =>
      [...글].reduce((a, c) => a + (c.charCodeAt(0) > 0x2000 ? 1 : " ·.".includes(c) ? 0.35 : 0.6), 0);
    const 긴것 = 업데이트내역.filter((u) => 폭(u.제목) > 제목최대폭).map((u) => `${u.날짜} ${u.제목}`);
    expect(긴것).toEqual([]);
  });

  it("12월 10일 배포한 것이 적혀 있다", () => {
    /* 매출 되살림, 켜고 끄기, 업데이트 내역 탭 — 나중에 위에 더해져도 이 날은 그대로 */
    const 그날 = 업데이트내역.find((u) => u.날짜 === "2026-12-10");
    expect(그날).toBeDefined();
    const 글 = 그날!.항목.map((h) => h.글).join(" ");
    expect(글).toMatch(/매출/);
    expect(글).toMatch(/누르면 그 항목이 빠지고/);
    expect(글).toMatch(/업데이트 내역 탭/);
  });
});

describe("날짜글", () => {
  it("연월일과 요일", () => {
    expect(날짜글("2026-12-10")).toBe("2026.12.10 (목)");
    expect(날짜글("2026-10-08")).toBe("2026.10.08 (목)");
    expect(날짜글("2026-11-01")).toBe("2026.11.01 (일)");
  });

  it("모양이 틀리면 그대로 돌려준다", () => {
    expect(날짜글("언젠가")).toBe("언젠가");
  });
});

describe("화면", () => {
  it("처음에는 최근 몇 번만, 더 보기로 나머지", async () => {
    const 내역 = 가짜내역(처음보일수 + 3);
    render(<UpdateLogTab 내역={내역} />);
    const 목록 = screen.getByRole("list", { name: "업데이트 내역" });
    expect(within(목록).getAllByRole("heading")).toHaveLength(처음보일수);
    expect(screen.queryByText(`배포 ${처음보일수 + 1}`)).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "이전 내역 3번 더 보기" }));
    expect(within(목록).getAllByRole("heading")).toHaveLength(처음보일수 + 3);
    expect(screen.getByText(`배포 ${처음보일수 + 3}`)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /더 보기/ })).toBeNull();
  });

  it("게시판처럼 제목만 보이고, 누르면 그 배포의 바뀐 것들이 펼쳐진다", async () => {
    render(<UpdateLogTab 내역={가짜내역(3)} />);
    // 처음엔 내용이 하나도 없다 — 제목·날짜·개수만
    expect(screen.queryByText("기능 1")).toBeNull();
    expect(screen.getAllByText("2가지")).toHaveLength(1);   // 1번째 배포만 보안이 하나 더
    const 단추 = screen.getByRole("button", { name: "배포 1" });
    expect(단추).toHaveAttribute("aria-expanded", "false");

    await userEvent.click(단추);
    expect(단추).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("기능 1")).toBeInTheDocument();
    expect(screen.getByText("보안 1")).toBeInTheDocument();
    expect(document.getElementById(단추.getAttribute("aria-controls")!)).toContainElement(screen.getByText("기능 1"));
    expect(screen.queryByText("기능 2")).toBeNull();          // 다른 배포는 닫힌 그대로

    await userEvent.click(단추);
    expect(단추).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("기능 1")).toBeNull();
  });

  it("적으면 더 보기 단추가 없다", () => {
    render(<UpdateLogTab 내역={가짜내역(3)} />);
    expect(screen.queryByRole("button", { name: /더 보기/ })).toBeNull();
  });

  it("'최신' 은 맨 위 하나에만", () => {
    render(<UpdateLogTab 내역={가짜내역(4)} />);
    const 최신 = screen.getAllByText("최신");
    expect(최신).toHaveLength(1);
    const 첫칸 = screen.getAllByRole("heading")[0].closest("li")!;
    expect(within(첫칸).getByText("최신")).toBeInTheDocument();
  });

  it("종류로 거르면 그 종류가 없는 날은 빠진다", async () => {
    const 내역 = 가짜내역(7);          // 보안은 1·4·7번째에만
    render(<UpdateLogTab 내역={내역} />);
    await userEvent.click(screen.getByRole("tab", { name: /보안/ }));
    const 제목들 = screen.getAllByRole("heading").map((h) => h.textContent);
    expect(제목들).toEqual(["배포 1", "배포 4", "배포 7"]);
    // 펼쳐 보면 고른 종류만 있다
    await userEvent.click(screen.getByRole("button", { name: "배포 4" }));
    expect(screen.getByText("보안 4")).toBeInTheDocument();
    expect(screen.queryByText("기능 4")).toBeNull();

    await userEvent.click(screen.getByRole("tab", { name: /전체/ }));
    expect(screen.getAllByRole("heading")).toHaveLength(7);
  });

  it("탭 옆 숫자가 실제 항목 수와 같고, 없는 종류는 탭이 없다", () => {
    render(<UpdateLogTab 내역={가짜내역(7)} />);
    expect(screen.getByRole("tab", { name: /전체/ })).toHaveTextContent("전체10");
    expect(screen.getByRole("tab", { name: /새 기능/ })).toHaveTextContent("새 기능7");
    expect(screen.getByRole("tab", { name: /보안/ })).toHaveTextContent("보안3");
    expect(screen.queryByRole("tab", { name: /디자인/ })).toBeNull();
  });

  it("요약 줄 — 배포 수·바뀐 것 수·마지막 날", () => {
    render(<UpdateLogTab 내역={가짜내역(5)} />);
    const 요약 = screen.getByText(/배포/, { selector: "p" });
    expect(요약).toHaveTextContent("배포 5번");
    expect(요약).toHaveTextContent("바뀐 것 7가지");
    expect(요약).toHaveTextContent("마지막 업데이트 2026.12.20");
  });

  it("빈 내역이면 안내만", () => {
    render(<UpdateLogTab 내역={[]} />);
    expect(screen.getByText("아직 업데이트 내역이 없습니다")).toBeInTheDocument();
  });

  it("실제 자료로 그려도 맨 위가 최신이다", () => {
    render(<UpdateLogTab />);
    const 첫칸 = screen.getAllByRole("heading")[0].closest("li")!;
    expect(within(첫칸).getByText(날짜글(업데이트내역[0].날짜))).toBeInTheDocument();
    expect(within(첫칸).getByText("최신")).toBeInTheDocument();
  });
});

describe("관리자 화면에 붙어 있다", () => {
  const 코드 = 관리자원문();
  it("탭 목록과 내용 자리", () => {
    expect(코드).toMatch(/id: "updates",\s+Icon: History,\s+label: "업데이트 내역"/);
    expect(코드).toMatch(/tab === "updates"\s+&& <UpdateLogTab \/>/);
  });
});
