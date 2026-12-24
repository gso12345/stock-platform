/**
 * 서버(backend/)의 원문 읽기 — 화면 시험이 서버와 짝이 맞는지 볼 때 쓴다.
 *
 * 서버의 큰 파일은 주제별 파일이 든 폴더로 나눠 두었다. 확장자 없이 길을 주면 파일이든 폴더든 그 안의 .py 를 모두
 * 이어 붙여 준다 — 폴더의 __init__.py 하나만 읽으면 시험은 계속 통과하면서 아무것도 안 지키게 된다.
 */
import fs from "fs";
import path from "path";

const 백엔드 = path.resolve(__dirname, "../../../backend");

/** 서버원문("app/services/market/ranking_service") */
export function 서버원문(길: string): string {
  const 자리 = path.join(백엔드, 길);
  if (fs.existsSync(`${자리}.py`)) return fs.readFileSync(`${자리}.py`, "utf-8");
  return fs.readdirSync(자리).filter((f) => f.endsWith(".py")).sort()
    .map((f) => fs.readFileSync(path.join(자리, f), "utf-8")).join("\n");
}
