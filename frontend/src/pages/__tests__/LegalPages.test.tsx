/** 처리방침·약관·계정 삭제 안내 — 하는 일과 적은 말이 어긋나지 않게. */
import fs from "fs";
import path from "path";
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import Privacy from "../Privacy";
import Terms from "../Terms";
import DeleteAccount from "../DeleteAccount";
import 길모음 from "../../main.tsx?raw";
import { 서버원문 } from "@/test/serverSource";
import { 앱이름, 앱이름한글 } from "@/constants/appName";

const 글 = (화면: JSX.Element) => {
  const { container, unmount } = render(<MemoryRouter>{화면}</MemoryRouter>);
  const t = container.textContent ?? "";
  unmount();
  return t;
};

describe("탈퇴", () => {
  it("세 화면 모두 '모두 지운다' 고 말하고, 남긴다고 하지 않는다", () => {
    for (const t of [글(<Privacy />), 글(<Terms />), 글(<DeleteAccount />)]) {
      expect(t).toMatch(/모두 (삭제|지워)/);
      expect(t).toContain("되돌릴 수 없");
      expect(t).not.toMatch(/삭제되지 않|삭제하지 않고 보관|다시 가입할 수 없/);
    }
  });

  it("지운다고 적은 표를 서버가 정말 지운다", () => {
    const 지우는것 = 서버원문("app/services/account_delete");
    for (const 표 of ["stock_posts", "stock_comments", "dm_messages", "watchlist_items", "portfolio_trades", "strategies",
      "backtest_results", "screening_presets", "price_alerts", "guru_follows", "push_subscriptions", "user_profiles",
      "notifications", "user_blocks", "reports"]) {
      expect(지우는것, 표).toContain(표);
    }
  });
});

describe("가입", () => {
  it("만 14세 미만은 받지 않는다고 적는다", () => {
    expect(글(<Privacy />)).toContain("만 14세 미만은 가입할 수 없");
    expect(글(<Terms />)).toContain("만 14세 미만은 가입할 수 없");
  });
});

it("계정 삭제 안내는 로그인 없이 주소로 열린다 — 앱 이름, 지우는 차례, 남는 기간", () => {
  // 앱의 틀(<Route path="/" element={<Layout />}>) 밖에 있다
  const 틀앞 = 길모음.slice(0, 길모음.indexOf('path="/" element={<Layout'));
  expect(틀앞).toContain('path="/delete-account"');
  const t = 글(<DeleteAccount />);
  for (const 말 of [앱이름, "회원 탈퇴", "30일"]) expect(t).toContain(말);
});

it("약관과 처리방침은 어느 서비스의 것인지 영어 이름과 한글 이름으로 밝힌다", () => {
  for (const t of [글(<Privacy />), 글(<Terms />)]) expect(t).toContain(`${앱이름}(${앱이름한글}, 이하 "서비스")`);
});

it("맡긴 곳을 연락처·실제 서버 위치와 함께 적는다", () => {
  const t = 글(<Privacy />);
  for (const 말 of ["Render Services, Inc.", "Supabase, Inc.", "Vercel Inc.", "서버 위치: 미국", "거부하는 방법"]) expect(t).toContain(말);
  // 서버의 설정(render.yaml)과 같은 곳이어야 한다 — 서버를 옮기면 여기도 함께 고친다
  expect(fs.readFileSync(path.resolve(__dirname, "../../../../render.yaml"), "utf-8")).toMatch(/^\s*region: oregon$/m);
});

it("다른 이용자에게 보이는 것을 화면이 하는 그대로 적는다", () => {
  const t = 글(<Privacy />);
  for (const 말 of ["닉네임을 정하지 않으면", "비중", "함께 보이기로 고른 글에서만", "아이디와 이메일 주소는 다른 이용자에게 보이지 않"]) {
    expect(t).toContain(말);
  }
});

it("바뀌기 7일 전에 알린다고 적은 대로, 시행일은 알린 날보다 7일 넘게 뒤다", () => {
  for (const t of [글(<Privacy />), 글(<Terms />)]) {
    expect(t).toMatch(/7일 전에 (안내|공지)/);
    const 날 = [...t.matchAll(/(\d{4})년 (\d+)월 (\d+)일/g)].slice(0, 2).map((m) => Date.UTC(+m[1], +m[2] - 1, +m[3]));
    expect(t).toMatch(/알린 날 .+ · 시행일 /);
    expect((날[1] - 날[0]) / 86_400_000).toBeGreaterThanOrEqual(7);
  }
});

it("올리면 안 되는 글을 약관이 정하고 금지한다 — 스토어가 사용자 글이 있는 앱에 요구한다", () => {
  const t = 글(<Terms />);
  for (const 말 of ["욕설, 혐오 표현", "음란·폭력적", "제7조 제3항에 해당하는 게시물을 올리거나", "괴롭히거나 협박하는 행위"]) expect(t).toContain(말);
});

it("화면 오류를 보낸다는 것도 적는다", () => {
  expect(글(<Privacy />)).toContain("화면에 오류가 났을 때의 오류 내용");
  expect(서버원문("app/core/errors")).not.toContain("SessionLocal");     // 메모리에만 둔다고 적은 대로
});
