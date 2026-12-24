/**
 * 읽는 줄 — 십자선이 가리키는 봉의 값을 차트 위 한 줄에 적는다.
 *
 * 지금까지는 값을 **눈으로 어림**해야 했다. 축 눈금 사이에 있는
 * 봉의 종가가 얼마인지, 그날 RSI 가 정확히 몇이었는지 알 방법이
 * 없었다. 전문적인 분석은 거기서 시작한다 — '이 봉에서 RSI 가
 * 30을 깼나' 는 어림으로 답할 수 있는 물음이 아니다.
 *
 * 차트 위에 겹치지 않고 한 줄을 따로 둔다. 겹쳐 놓으면 왼쪽 위
 * 봉들을 가리는데, 그 자리가 보통 제일 오래된 구간이라 추세의
 * 시작점이 안 보인다.
 */
import { 본값글, type 읽은봉 } from "./readout";

export function 읽는줄({ 읽은값, isKR, 포인트, 오름클래스, 내림클래스 }: {
  읽은값: 읽은봉;
  isKR: boolean;
  포인트: boolean;
  오름클래스: string;
  내림클래스: string;
}) {
  /** 읽는 줄에 쓸 값 표기 — 축과 같은 규칙이어야 한다.
   *  축은 ₩1,234,000 인데 읽는 줄만 1234000 이면 같은 값이 두 모양이 된다 */
  const 값글 = (v: number) => 본값글(v, isKR, 포인트);
  /* 시·고·저는 전날 종가와 견줘 색을 고른다 — 높으면 오름 색, 낮으면 내림 색, 같으면 그냥 글자 색.
     예전엔 고가는 늘 오름 색·저가는 늘 내림 색이라, 전날보다 낮게 열고 낮게 끝난 날의 고가도 '올랐다' 로
     읽혔다 */
  const 견줘색 = (v: number) => {
    const 앞 = 읽은값?.전일종가;
    return 앞 == null || v === 앞 ? "text-text-secondary" : v > 앞 ? 오름클래스 : 내림클래스;
  };

  return (
    <div className="flex items-center gap-x-3 gap-y-0.5 flex-wrap px-2 py-1.5 text-2xs
                    border-b border-border bg-bg-elevated/40 font-mono tabular-nums"
         data-testid="읽는줄">
      <span className="text-text-muted font-sans">{읽은값.날짜}</span>
      <span className="text-text-dim">시 <b className={`font-semibold ${견줘색(읽은값.시가)}`}>{값글(읽은값.시가)}</b></span>
      <span className="text-text-dim">고 <b className={`font-semibold ${견줘색(읽은값.고가)}`}>{값글(읽은값.고가)}</b></span>
      <span className="text-text-dim">저 <b className={`font-semibold ${견줘색(읽은값.저가)}`}>{값글(읽은값.저가)}</b></span>
      <span className="text-text-dim">종 <b className="text-text-primary font-bold">{값글(읽은값.종가)}</b></span>
      {읽은값.등락률 != null && (
        <span className={`font-semibold ${읽은값.등락률 >= 0 ? 오름클래스 : 내림클래스}`}>
          {읽은값.등락률 >= 0 ? "+" : ""}{읽은값.등락률.toFixed(2)}%
        </span>
      )}
      {읽은값.거래량 > 0 && (
        <span className="text-text-dim">량 <b className="text-text-secondary font-semibold">
          {읽은값.거래량.toLocaleString()}</b></span>
      )}
      {/* 켜 둔 지표의 그날 값. 지표를 켜는 이유가 이 숫자다 */}
      {Object.entries(읽은값.지표).map(([이름, v]) => (
        <span key={이름} className="text-text-dim">
          {이름} <b className="text-text-secondary font-semibold">
            {Math.abs(v) >= 10_000 ? Math.round(v).toLocaleString() : v.toFixed(2)}</b>
        </span>
      ))}
    </div>
  );
}
