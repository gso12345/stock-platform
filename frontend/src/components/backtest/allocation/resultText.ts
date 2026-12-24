/** 자산배분 결과의 숫자 적기와 그래프 축 — 여러 그래프가 같이 쓴다. */
import { 짧은돈 } from "@/utils/formatters";

/** 세로축 눈금 — 통화에 맞는 단위로 줄인다.
 *
 *  처음에는 `${Math.round(v / 10000)}만` 하나로 끝냈는데 두 가지가 틀렸다.
 *
 *  ① **통화를 안 봤다.** 달러로 보고 있어도 '만' 이 붙는다. $10,000 이
 *     '1만' 으로 나오는데, 달러를 만 단위로 세는 사람은 없다.
 *  ② **큰 수에서 무너진다.** 축 너비가 54px 인데 '1000000000만' 같은
 *     라벨이 나와 그래프를 덮는다(실제로 찍어 보고 알았다).
 *
 *  원화는 이 저장소가 이미 쓰는 만/억/조 규칙(짧은돈)을 그대로 따른다 —
 *  화면마다 다른 규칙을 쓰면 같은 금액이 자리마다 다르게 보인다. */
export function 눈금글(v: number, 통화: "KRW" | "USD"): string {
  if (!v) return "0";
  const a = Math.abs(v);
  if (통화 === "KRW") {
    /* 짧은돈 은 조 단위에 소수 한 자리를 붙인다 — 배당 달력에서는
       그 위가 안 나오니 맞는 선택이다. 여기서는 30년 적립을 돌릴 수
       있어 더 위가 나올 수 있고, '100.0조' 는 여섯 글자라 축을 넘는다.
       그 구간만 소수를 뗀다. */
    if (a >= 99_950_000_000_000) return `${Math.round(v / 1e12)}조`;
    return 짧은돈(v);
  }
  if (a >= 1e12) return `${(v / 1e12).toFixed(1)}T`;
  if (a >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `${Math.round(v / 1e3)}K`;
  return String(Math.round(v));
}

/** 못 잰 값은 '—' 로 적는다.
 *
 *  서버는 잴 수 없는 것을 null 로 준다(1년 미만의 연환산 등).
 *  물음표 접근자만 쓰면 'undefined%' 가 찍힌다 — 이 저장소에서
 *  이미 같은 것을 한 번 고쳤다.
 *
 *  소수 자리는 **늘 같게** 적는다. 끝의 0 을 떼면 같은 줄에 '+7.94% · +8.1% · -20%' 가 나란히 서고, 견주는 칸에서는
 *  '-20%' 옆에 '-25.7%' 가 와서 자릿수가 어긋난다(화면을 찍어 보고 찾았다). */
export function 수(v: number | null | undefined, 자리 = 2, 앞 = "", 뒤 = "") {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${앞}${v.toLocaleString("ko-KR", { minimumFractionDigits: 자리, maximumFractionDigits: 자리 })}${뒤}`;
}

/** 최대 낙폭 — 서버는 양수로 준다. 0 이면 빼기를 안 붙인다('-0.0%' 는 빠진 것처럼 읽힌다) */
export function 낙폭수(v: number | null | undefined) {
  return 수(v, 1, v ? "-" : "", "%");
}

export function 돈(v: number | null | undefined, 통화: "KRW" | "USD") {
  if (v == null || !Number.isFinite(v)) return "—";
  const 기호 = 통화 === "KRW" ? "₩" : "$";
  return `${기호}${Math.round(v).toLocaleString("ko-KR")}`;
}

/* ═══════════════════════════════════════════════════════════
   자산 흐름 — 로그 축과 벤치마크 겹치기
   ═══════════════════════════════════════════════════════════ */

/** 두 곡선을 **날짜로 맞춰** 한 배열로 합친다.
 *
 *  그냥 두 배열을 나란히 그리면 안 된다. 내 조합과 벤치마크는 겹치는
 *  거래일이 다를 수 있다 — 한국 자산이 섞이면 휴장일이 어긋나고, 월
 *  데이터로 재면 솎인 날이 다르다. 칸 번호로 짝지으면 2020년 값이
 *  2021년 자리에 그려지는데, 그래프는 멀쩡해 보인다.
 *
 *  내 곡선의 날짜를 기준으로 삼고, 벤치마크는 그 날에 있는 값만 얹는다.
 *  없는 날은 비워 둔다(recharts 가 알아서 잇는다). */
export function 맞춰합치기(
  내것: { date: string; value: number; invested?: number }[],
  벤치?: { date: string; value: number }[],
): { date: string; 내것: number; 벤치?: number; 넣은?: number }[] {
  const 표 = new Map((벤치 ?? []).map((x) => [x.date, x.value]));
  return 내것.map((x) => {
    const b = 표.get(x.date);
    const 칸: { date: string; 내것: number; 벤치?: number; 넣은?: number } =
      b == null ? { date: x.date, 내것: x.value } : { date: x.date, 내것: x.value, 벤치: b };
    /* 그날까지 넣은 돈 — 평가액이 이 선 위면 번 것이다(예전 응답에는 없다) */
    if (x.invested != null) 칸.넣은 = x.invested;
    return 칸;
  });
}

/** 세로축 설정 — 로그인가 아닌가.
 *
 *  차트 안에 직접 적으면 jsdom 에서는 검사할 수가 없다(recharts 가
 *  레이아웃을 안 그린다). 값을 돌려주는 함수로 빼 두면 로그를 켜고
 *  껐을 때 축이 실제로 바뀌는지 확인할 수 있다.
 *
 *  로그 축에서는 domain 을 auto 로 둬야 한다 — recharts 가 밑을 0 으로
 *  잡으면 log(0) 이라 아무것도 안 그린다. */
export function 축설정(로그켬: boolean) {
  return 로그켬
    ? { scale: "log" as const, domain: ["auto", "auto"] as const }
    : { scale: "auto" as const, domain: undefined };
}

/** 로그 축을 쓸 수 있나.
 *
 *  로그는 0 이나 음수를 못 그린다. 평가액이 0 이 되는 일은 드물지만
 *  전액 손실이면 실제로 0 이 나온다 — 그때 로그를 켜면 그래프가 통째로
 *  사라지고, 사용자는 앱이 고장 난 줄 안다. 못 쓸 때는 단추를 아예
 *  안 보여 준다. */
export function 로그가능(칸들: { 내것: number; 벤치?: number }[]): boolean {
  return 칸들.every((x) => x.내것 > 0 && (x.벤치 == null || x.벤치 > 0));
}

/** 해마다 % — 늘 소수 둘째 자리, 플러스면 '+'. 반올림해서 0 이면 '-0.00%'·'+0.00%' 가 아니라 '0.00%' */
export const 해글 = (v: number) => {
  const 글 = v.toFixed(2);
  if (Number(글) === 0) return "0.00%";
  return `${v > 0 ? "+" : ""}${글}%`;
};

/** 낙폭 % 를 늘 소수 둘째 자리로 — 서버의 -34.0 은 그대로 적으면 '-34%' 가 되어 바로 아래 '-5.23%' 와 자릿수가 어긋난다 */
export const 낙폭글 = (v: number) => `${v.toFixed(2)}%`;
