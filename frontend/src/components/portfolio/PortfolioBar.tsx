/** 포트폴리오 칩 줄 — 전체와 포트폴리오마다 하나, 끝에 '관리'. 끌어서 차례를 바꾼다. */
import { 칩탭모양, 칩줄모양, 칩자리표시 } from "@/components/ui";
import { use끝흐림 } from "@/hooks/useEdgeFade";
import { Settings2 } from "lucide-react";
import { PortfolioPill, AddPortfolioButton } from "./PortfolioModals";
import { useNavigate } from "react-router-dom";
import type { 포트폴리오묶음 } from "@/hooks/portfolio/usePortfolioGroups";
import type { 포트폴리오순서 } from "@/hooks/portfolio/usePortfolioReorder";

export function 포트폴리오칩줄({ isLoggedIn, 묶음, 순서, 종목수, 관리열기 }: {
  isLoggedIn: boolean;
  묶음: 포트폴리오묶음;
  순서: 포트폴리오순서;
  종목수: number;
  관리열기: () => void;
}) {
  const navigate = useNavigate();
  const { portfolios, selectedPortfolioId, setSelectedPortfolioId, isAllView, 뺀수, 넣은포트폴리오, totalItemCount,
          포트폴리오받는중, createPortfolioMutation } = 묶음;
  const { localPortfolioOrder, dragPortfolioId, dropPortfolioId, handlePortfolioTabClick, handlePortfolioDragStart, handlePortfolioDragOver,
          handlePortfolioDrop, handlePortfolioTouchStart, handlePortfolioTouchMoveGated, handlePortfolioTouchEnd } = 순서;
  const [포트폴리오줄, 포트폴리오줄흐림] = use끝흐림<HTMLDivElement>();   // 포트폴리오 칩 줄 — 넘치면 끝을 흐린다

  return (
    <div className="flex items-center gap-2">
      <div ref={포트폴리오줄} className={`${칩줄모양} flex-1 min-w-0 ${포트폴리오줄흐림}`}>
        {!isLoggedIn && (
          <span className={칩탭모양(true)}>
            전체 <span className="num text-2xs opacity-70">{종목수}</span>
          </span>
        )}
        {isLoggedIn && portfolios.length > 0 && (
          <>
            <button
              onClick={() => setSelectedPortfolioId("all")}
              aria-pressed={isAllView}
              title={뺀수 > 0 ? `포트폴리오 ${portfolios.length}곳 중 ${넣은포트폴리오.length}곳을 합쳐 보여요 — 관리에서 바꿔요` : undefined}
              className={칩탭모양(isAllView)}
            >
              <span>전체</span>
              <span className="num text-2xs opacity-70">{totalItemCount}</span>
              {뺀수 > 0 && (
                <span className="text-2xs opacity-70">· {넣은포트폴리오.length}/{portfolios.length}곳</span>
              )}
            </button>
            {(localPortfolioOrder ?? portfolios).map((pf) => (
              <PortfolioPill
                key={pf.id}
                portfolio={pf}
                active={pf.id === selectedPortfolioId}
                onSelect={() => handlePortfolioTabClick(pf)}
                draggable={portfolios.length > 1}
                isDragging={dragPortfolioId === pf.id}
                isDropTarget={dropPortfolioId === pf.id}
                onDragStart={() => handlePortfolioDragStart(pf)}
                onDragOver={(e) => handlePortfolioDragOver(e, pf.id)}
                onDrop={handlePortfolioDrop}
                onTouchStart={(e) => handlePortfolioTouchStart(pf, e)}
                onTouchMove={handlePortfolioTouchMoveGated}
                onTouchEnd={handlePortfolioTouchEnd}
              />
            ))}
          </>
        )}
        {/* 처음 받는 중이면 이름 자리를 둔다 — 예전에는 받기 전에 '+ 포트폴리오' 가 떠, 계좌가 없는 줄 알았다.
            한 번 받은 이름은 오래 남겨 두어(api/queryPersist 의 이름목록최대나이) 다음부터는 곧바로 보인다 */}
        {isLoggedIn && portfolios.length === 0 && 포트폴리오받는중 && <칩자리표시 />}
        {isLoggedIn && portfolios.length === 0 && !포트폴리오받는중 && (
          <AddPortfolioButton onAdd={(name) => createPortfolioMutation.mutate(name)} />
        )}
      </div>
      {(isLoggedIn ? portfolios.length > 0 : true) && (
        <button
          onClick={() => isLoggedIn ? 관리열기() : navigate("/login")}
          aria-label="포트폴리오 관리"
          className={`${칩탭모양(false)} border-dashed text-text-muted`}
          title={isLoggedIn ? "포트폴리오 추가·이름·순서, 전체에 넣을 것 고르기" : "로그인하면 포트폴리오를 만들 수 있어요"}
        >
          <Settings2 size={13} />관리
        </button>
      )}
    </div>
  );
}
