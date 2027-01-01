/**
 * 브라우저 탭 제목 — 예전엔 투자 대가 두 화면만 제목을 달고 나머지는 모두 index.html 의 제목 하나였다
 * (사용자: "덜된 것 모두 고쳐주고"). 이제 모든 화면이 제 제목을 단다.
 */
import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 앱이름 } from "@/constants/appName";
import { 검색화면 } from "@/constants/searchPages";
import 글화면틀 from "@/components/common/DocPage.tsx?raw";

const 화면들 = import.meta.glob("../../pages/*.tsx", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

function 제목단것({ 제목 }: { 제목: string | null }) {
  use문서제목(제목);
  return null;
}

describe("use문서제목", () => {
  it("제목 뒤에 앱 이름을 붙이고, 화면을 떠나면 첫 화면의 제목으로 되돌린다", () => {
    // 처음 연 HTML 의 제목으로 되돌리면 안 된다 — 투자 대가부터 열면 그 HTML 의 제목은 '투자 대가 …' 다
    document.title = "투자 대가부터 연 탭";
    const { unmount } = render(<제목단것 제목="엔비디아 (NVDA)" />);
    expect(document.title).toBe(`엔비디아 (NVDA) — ${앱이름}`);
    unmount();
    expect(document.title).toBe(검색화면.home.이름);
  });

  it("첫 화면의 제목에는 앱 이름이 이미 있어 한 번 더 붙이지 않는다", () => {
    render(<제목단것 제목={검색화면.home.이름} />);
    expect(document.title).toBe(검색화면.home.이름);
    expect(document.title.split(앱이름)).toHaveLength(2);
  });

  it("제목을 아직 모르면(받는 중) 건드리지 않는다", () => {
    document.title = "그대로";
    render(<제목단것 제목={null} />);
    expect(document.title).toBe("그대로");
  });
});

describe("모든 화면이 탭 제목을 단다", () => {
  const 파일들 = Object.entries(화면들);

  it("화면 파일을 다 읽었다", () => {
    expect(파일들.length).toBeGreaterThanOrEqual(28);
  });

  it.each(파일들.map(([경로, 글]) => [경로.split("/").pop()!, 글]))("%s", (_이름, 글) => {
    // 약관·처리방침 같은 글 화면은 공통 틀(DocPage)이 제목을 단다 — 화면은 제목을 넘기기만 한다
    if (글.includes('from "@/components/common/DocPage"')) {
      expect(글).toMatch(/<DocPage 제목="[^"]+"/);
      expect(글화면틀).toMatch(/\buse문서제목\(제목\)/);
      return;
    }
    expect(글).toMatch(/import \{ use문서제목 \} from "@\/hooks\/useDocumentTitle";/);
    expect(글).toMatch(/\buse문서제목\(/);
  });

  it("종목 상세는 '이름 (기호)' — 받기 전엔 기호만", () => {
    const 글 = 화면들["../../pages/StockDetail.tsx"];
    expect(글).toMatch(/use문서제목\(올바른종목 \? \(이름 && 이름 !== 탭기호 \? `\$\{이름\} \(\$\{탭기호\}\)` : 탭기호\) : null\)/);
  });

  it("프로필·대화방은 갈림(불러오는 중·없음)보다 먼저 부른다 — 훅 차례가 바뀌지 않게", () => {
    for (const [파일, 갈림] of [["UserProfile.tsx", "if (isLoading ||"], ["ChatRoom.tsx", "if (!isLoggedIn) {"]] as const) {
      const 글 = 화면들[`../../pages/${파일}`];
      expect(글.indexOf("use문서제목(")).toBeGreaterThan(0);
      expect(글.indexOf("use문서제목(")).toBeLessThan(글.indexOf(갈림));
    }
  });
});
