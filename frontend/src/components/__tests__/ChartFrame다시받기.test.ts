/**
 * 그래프 코드(recharts)를 받다 실패하면 **잊고 다음에 다시 받는다** — 점검(사용자: "백테스팅 자산배분 전체코드를 보고
 * 개선할 점과 추가할 점,성능 및 보안점검을 해줘")에서 찾음.
 *
 * 실패한 약속을 들고 있으면 한 번 끊긴 뒤로(폰 망이 잠깐 끊겼거나, 배포로 옛 조각 파일이 사라졌거나) 모든 그래프가
 * 새로 고칠 때까지 깜빡이는 빈 자리로 남았다. 이 파일은 모듈을 처음 읽는 곳이라 받아 둔 것이 없다(파일마다 따로 읽힌다).
 */
import { describe, it, expect } from "vitest";
import { 그래프받기 } from "../chart/ChartFrame";

describe("그래프받기", () => {
  it("실패하면 잊고, 다음 부를 때 다시 받는다 — 받은 뒤로는 다시 안 받는다", async () => {
    let 부름 = 0;
    const 실패 = () => { 부름 += 1; return Promise.reject(new Error("조각 파일을 못 받았다")); };
    await expect(그래프받기(실패 as never)).rejects.toThrow("조각 파일");
    const 가짜 = { 이름: "recharts" } as never;
    const 성공 = () => { 부름 += 1; return Promise.resolve(가짜); };
    await expect(그래프받기(성공)).resolves.toBe(가짜);
    expect(부름, "실패한 뒤 다시 받지 않았다").toBe(2);
    await expect(그래프받기(실패 as never)).resolves.toBe(가짜);
    expect(부름, "받아 둔 것이 있는데 또 받았다").toBe(2);
  });
});
