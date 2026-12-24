/** 선행PER 이 어떤 셈인지 — 표 바로 밑 한 줄. 그때의 컨센서스는 무료 자료에 남아 있지 않아, 지난 해는 다음 해에
 *  실제로 나온 EPS 로 셈한다(utils/financialTable 지난선행PER). 위 칸과 gap-4 로 떨어지지 않게 -mt-2 */
export function 선행PER설명({ 붙임 = true }: { 붙임?: boolean } = {}) {
  return (
    <p data-testid="선행PER설명" className={`${붙임 ? "-mt-2" : "mt-2"} text-2xs leading-relaxed text-text-dim`}>
      선행PER — 지난 해: 그해 말 주가 ÷ 다음 해 EPS · 예상 열: 지금 주가 ÷ 그해 예상 EPS
    </p>
  );
}
