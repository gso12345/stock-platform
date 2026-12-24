import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { useAuthStore } from "@/store/authStore";
import { communityApi, portfolioApi, dashboardApi, watchlistApi } from "@/api/stocks";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { usePricesStream } from "@/hooks/useWebSocket";
import { mergeEffectivePrices, indexPricesBySymbol, lookupPrice } from "@/utils/prices";
import { Save, Palette, Globe, Lock, FileText, Camera, X, User } from "lucide-react";
import 로그인필요 from "@/components/account/LoginRequired";
import PortfolioChart from "@/components/portfolio/PortfolioChart";
import { timeAgo } from "@/utils/formatters";
import { 못불러옴 } from "@/components/ui";
import 계정보안 from "@/components/account/AccountSecurity";
import 회원탈퇴 from "@/components/account/AccountWithdraw";
import { use보유목록 } from "@/hooks/usePortfolioItems";
import { 시세열쇠, 시세대상 } from "@/constants/portfolioQuery";
import { use문서제목 } from "@/hooks/useDocumentTitle";

const AVATAR_COLORS_DISPLAY = [
  { label: "파랑", dot: "bg-accent-blue",    ring: "bg-accent-blue/20 text-accent-blue border-accent-blue/30"    },
  { label: "보라", dot: "bg-accent-purple",  ring: "bg-accent-purple/20 text-accent-purple border-accent-purple/30"  },
  { label: "초록", dot: "bg-accent-green", ring: "bg-accent-green/20 text-accent-green border-accent-green/30" },
  { label: "황금", dot: "bg-accent-yellow",   ring: "bg-accent-yellow/20 text-accent-yellow border-accent-yellow/30"   },
  { label: "빨강", dot: "bg-accent-red",    ring: "bg-accent-red/20 text-accent-red border-accent-red/30"    },
  { label: "하늘", dot: "bg-accent-cyan",    ring: "bg-accent-cyan/20 text-accent-cyan border-accent-cyan/30"    },
];


export default function MyPage() {
  use문서제목("마이페이지");
  const { isLoggedIn, username, userId } = useAuthStore();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: profile, isLoading, isError: 못받음, error: 실패사유, refetch: 다시받기 } = useQuery({
    queryKey: ["myProfile"],
    queryFn: communityApi.getMyProfile,
    enabled: isLoggedIn,
    staleTime: 120_000,
  });

  const { data: publicProfile } = useQuery({
    queryKey: ["userPublicProfile", userId],
    queryFn: () => communityApi.getUserPublicProfile(userId!),
    enabled: isLoggedIn && !!userId,
    staleTime: 120_000,
  });

  const { data: portfolios } = useQuery({
    queryKey: ["portfolios"],
    queryFn: portfolioApi.getPortfolios,
    enabled: isLoggedIn,
  });

  // Portfolio.tsx와 동일한 queryKey → 내자산 캐시 공유
  const { data: allItems = [] } = use보유목록(isLoggedIn);

  const { data: fxData } = useQuery({
    queryKey: ["exchange-rate"],
    queryFn: () => dashboardApi.getExchangeRate(),
    staleTime: 300_000,
    /* 서버가 이 값을 300초 담아 둔다. 60초마다 물으면 다섯 번 중
       네 번은 같은 답을 받으려고 왕복하는 셈이다 — CPU 0.15개에서는
       그 왕복 자체가 비용이다 */
    refetchInterval: 300_000,
  });
  const exchangeRate: number = (fxData as any)?.value ?? 0;

  const { data: activity } = useQuery({
    queryKey: ["userActivity", userId],
    queryFn: () => communityApi.getUserActivity(userId!),
    enabled: isLoggedIn && !!userId,
    staleTime: 120_000,
  });

  /* 더보기 화면의 "프로필 수정"이 ?edit=1 로 들어온다. 그냥 /mypage 로
     보내면 편집 패널이 접힌 채라 한 번 더 눌러야 한다 */
  const [검색값] = useSearchParams();
  const [editMode, setEditMode] = useState(() => 검색값.get("edit") === "1");
  const [nickname, setNickname] = useState("");
  const [avatarColor, setAvatarColor] = useState(0);
  const [bio, setBio] = useState("");
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const [visibilityMap, setVisibilityMap] = useState<Record<number, boolean>>({});

  // Portfolio.tsx와 동일: 현금 제외
  /* 시세 대상을 고르는 규칙과 조회 이름표는 한 군데서만 만든다
     (constants/portfolioQuery). 손으로 적으면 반드시 어긋나고, 어긋나면
     보유 목록에 딸려 온 시세가 **다른 서랍에 들어가** 그냥 버려진다 —
     화면에는 아무 표시가 안 나고 그냥 왕복이 한 번 더 늘 뿐이다. */
  const priceableItems = useMemo(() => 시세대상(allItems as any[]), [allItems]);

  // Portfolio.tsx와 동일한 queryKey → 내자산 가격 캐시 공유
  const { data: batchPrices } = useQuery({
    queryKey: 시세열쇠(allItems as any[]),
    queryFn: () => watchlistApi.getPrices(
      priceableItems.map((i: any) => i.symbol),
      priceableItems.map((i: any) => i.market)
    ),
    enabled: priceableItems.length > 0,
    staleTime: 120_000,
  });

  // Portfolio.tsx와 동일: WebSocket 실시간 가격 (HTTP 배치 보완)
  const [wsPrices, setWsPrices] = useState<any[] | null>(null);
  const priceSymbols = useMemo(() => priceableItems.map((i: any) => i.symbol), [priceableItems]);
  const priceMarkets = useMemo(() => priceableItems.map((i: any) => i.market), [priceableItems]);
  usePricesStream(priceSymbols, priceMarkets, useCallback((prices: any[]) => {
    setWsPrices(prices);
  }, []));
  const effectivePrices = useMemo(
    () => mergeEffectivePrices(wsPrices, batchPrices),
    [wsPrices, batchPrices],
  );

  // Portfolio.tsx와 동일: item.id 기준 priceMap (배열 순서가 아닌 심볼로 매칭)
  const priceBySymbol = useMemo(() => indexPricesBySymbol(effectivePrices), [effectivePrices]);
  const priceMap = useMemo(() => {
    const map: Record<number, number> = {};
    priceableItems.forEach((item: any) => {
      const d = lookupPrice(priceBySymbol, item.symbol);
      if (d?.price != null) map[item.id] = d.price;
    });
    return map;
  }, [priceableItems, priceBySymbol]);

  const pfForChart = useMemo(() => {
    if (!portfolios || !allItems.length) return [];
    return (portfolios as any[])
      .filter((pf: any) => pf.is_public)
      .map((pf: any) => ({
        id: pf.id,
        name: pf.name,
        items: (allItems as any[])
          .filter((i: any) => i.portfolioId === pf.id)
          .map((i: any) => {
            const currentPrice = priceMap[i.id];
            // YF 실시간 가격은 항상 USD — currency 필드 오설정과 무관하게 market 기준으로 환산
            const isUSDStock = i.market === "US" || i.market === "ETF";
            const fx = isUSDStock ? exchangeRate : 1;
            // fx=0 이면 환율 미로드 상태 — undefined 반환해 PortfolioChart 내 fallback 사용
            const currentValueKRW = currentPrice != null && currentPrice > 0 && fx > 0
              ? currentPrice * fx * i.shares
              : undefined;
            return { ...i, currentValueKRW };
          }),
      }));
  }, [portfolios, allItems, priceMap, exchangeRate]);

  /* 활동 글은 **누를 낌새가 보일 때만** 미리 받는다(마우스를 올리거나
     손가락이 닿거나 초점이 오면).

     예전에는 화면을 열자마자 활동 글을 전부(최대 15개) 미리 받았다. 글
     하나를 받을 때마다 서버는 조회수를 1 올리고 DB 를 열 번 넘게 오가므로,
     프로필을 한 번 열 때마다 0.15 CPU 서버에 무거운 요청이 열다섯 번
     몰리고 — 열어 보지도 않은 글들의 조회수가 올라갔다. */
  const 글미리받기 = (postId: number) => {
    if (qc.getQueryData(["post", postId])) return;
    qc.prefetchQuery({
      queryKey: ["post", postId],
      queryFn: () => communityApi.getPost(postId),
      staleTime: 120_000,
    });
  };

  const openActivityPost = (postId: number) => {
    navigate(`/post/${postId}`);
  };

  useEffect(() => {
    if (profile) {
      setNickname(profile.nickname ?? "");
      setAvatarColor(profile.avatar_color ?? 0);
      setBio(profile.bio ?? "");
      setAvatarUrl(profile.avatar_url ?? null);
    }
  }, [profile]);

  const handlePhotoSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        const size = 200;
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext("2d")!;
        const min = Math.min(img.width, img.height);
        const sx = (img.width - min) / 2;
        const sy = (img.height - min) / 2;
        ctx.drawImage(img, sx, sy, min, min, 0, 0, size, size);
        setAvatarUrl(canvas.toDataURL("image/jpeg", 0.85));
      };
      img.src = ev.target?.result as string;
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  };

  useEffect(() => {
    if (Array.isArray(portfolios)) {
      const map: Record<number, boolean> = {};
      portfolios.forEach((pf: any) => {
        map[pf.id] = pf.is_public ?? false;
      });
      setVisibilityMap(map);
    }
  }, [portfolios]);

  const updateMutation = useMutation({
    mutationFn: () =>
      communityApi.updateMyProfile({ nickname: nickname.trim(), avatar_color: avatarColor, bio: bio.trim(), avatar_url: avatarUrl ?? "" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["myProfile"] });
      setError(null);
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    },
    onError: (e: any) => {
      const detail = e?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "저장에 실패했습니다.");
    },
  });

  const visibilityMutation = useMutation({
    mutationFn: ({ portfolioId, isPublic }: { portfolioId: number; isPublic: boolean }) =>
      communityApi.setPortfolioVisibility(portfolioId, isPublic),
    onSuccess: (_data, vars) => {
      setVisibilityMap((prev) => ({ ...prev, [vars.portfolioId]: vars.isPublic }));
      qc.invalidateQueries({ queryKey: ["portfolios"] });
    },
  });

  /* 로그인 전에도 '내 프로필' 메뉴가 보인다 — 예전처럼 곧바로 로그인 화면으로 튕기지 않고 여기서 말한다 */
  if (!isLoggedIn) return <로그인필요 icon={User} 글="내 프로필을 보려면 로그인이 필요합니다" />;

  const displayName = nickname.trim() || username || "?";
  const colorCls = AVATAR_COLORS_DISPLAY[avatarColor % AVATAR_COLORS_DISPLAY.length];

  return (
    <div className="max-w-2xl mx-auto py-6 flex flex-col gap-5">
      {/* 프로필 카드 — 다른 사람에게 보이는 모습 */}
      {못받음 ? (
        <못불러옴 사유={실패사유} 다시={() => 다시받기()} />
      ) : isLoading ? (
        <div className="bg-bg-card border border-border rounded-2xl p-6 animate-pulse flex flex-col gap-4">
          <div className="flex gap-4">
            <div className="w-20 h-20 rounded-full bg-bg-elevated" />
            <div className="flex flex-col gap-2 flex-1">
              <div className="h-5 bg-bg-elevated rounded w-40" />
              <div className="h-4 bg-bg-elevated rounded w-24" />
              <div className="h-3 bg-bg-elevated rounded w-full" />
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-bg-card border border-border rounded-2xl p-6 flex flex-col gap-4">
          <div className="flex gap-4 items-start">
            <div className="relative shrink-0">
              {avatarUrl ? (
                <img src={avatarUrl} alt={displayName}
                  className="w-20 h-20 rounded-full object-cover border-2 border-border" />
              ) : (
                <div className={`w-20 h-20 rounded-full border-2 flex items-center justify-center font-bold text-3xl ${colorCls.ring}`}>
                  {displayName[0]?.toUpperCase()}
                </div>
              )}
              {editMode && (
                <button aria-label="사진 바꾸기" onClick={() => photoInputRef.current?.click()}
                  className="absolute bottom-0 right-0 w-7 h-7 bg-accent-blue rounded-full flex items-center justify-center border-2 border-bg-card hover:bg-accent-blue/90 transition-colors">
                  <Camera size={13} className="text-white" />
                </button>
              )}
            </div>
            <input ref={photoInputRef} type="file" accept="image/*" className="hidden" onChange={handlePhotoSelect} />
            <div className="flex-1 min-w-0">
              <div className="flex items-start justify-between gap-2 flex-wrap">
                <div>
                  <h1 className="text-xl font-bold text-text-primary">{displayName}</h1>
                  <p className="text-sm text-text-dim">@{username}</p>
                </div>
                <button
                  onClick={() => setEditMode(v => !v)}
                  className="px-4 py-1.5 text-sm font-semibold rounded-xl border border-border text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-all"
                >
                  {editMode ? "닫기" : "프로필 편집"}
                </button>
              </div>
              {profile?.bio && (
                <p className="text-sm text-text-secondary mt-2 leading-relaxed">{profile.bio}</p>
              )}
              {publicProfile && (
                <div className="flex items-center gap-5 mt-3">
                  <div className="flex flex-col items-center">
                    <span className="text-base font-bold text-text-primary">{publicProfile.follower_count}</span>
                    <span className="text-xs text-text-dim">팔로워</span>
                  </div>
                  <div className="flex flex-col items-center">
                    <span className="text-base font-bold text-text-primary">{publicProfile.following_count}</span>
                    <span className="text-xs text-text-dim">팔로잉</span>
                  </div>
                  <div className="flex flex-col items-center">
                    <span className="text-base font-bold text-text-primary">{publicProfile.post_count}</span>
                    <span className="text-xs text-text-dim">게시글</span>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* 프로필 편집 패널 (토글) */}
      {editMode && (
        <div className="bg-bg-card border border-border rounded-2xl p-6 flex flex-col gap-5">
          {/* 아이디 (읽기 전용) */}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1.5">아이디</label>
            <input
              readOnly
              value={username ?? ""}
              className="w-full px-3 py-2.5 bg-bg-elevated border border-border rounded-xl text-sm text-text-dim cursor-not-allowed focus:outline-none"
            />
          </div>

          {/* 닉네임 */}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1.5">닉네임</label>
            <input
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="닉네임을 입력하세요 (미설정 시 아이디로 표시)"
              maxLength={50}
              className="w-full px-3 py-2.5 bg-bg-elevated border border-border rounded-xl text-sm text-text-primary placeholder:text-text-dim focus:outline-none focus:border-accent-blue/50 transition-colors"
            />
            <p className="text-2xs text-text-dim mt-1">{nickname.length}/50</p>
          </div>

          {/* 아바타 색상 */}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-2">
              <span className="flex items-center gap-1.5">
                <Camera size={11} /> 프로필 사진
              </span>
            </label>
            <div className="flex items-center gap-3">
              <button onClick={() => photoInputRef.current?.click()}
                className="flex items-center gap-2 px-3 py-2 bg-bg-elevated border border-border rounded-xl text-xs text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-all">
                <Camera size={13} /> 사진 선택
              </button>
              {avatarUrl && (
                <button onClick={() => setAvatarUrl(null)}
                  className="flex items-center gap-1.5 px-3 py-2 bg-bg-elevated border border-border rounded-xl text-xs text-accent-red hover:border-accent-red/50 transition-all">
                  <X size={13} /> 사진 삭제
                </button>
              )}
              {avatarUrl && (
                <img src={avatarUrl} alt="미리보기" className="w-10 h-10 rounded-full object-cover border border-border" />
              )}
            </div>
          </div>

          {/* 아바타 색상 (사진 없을 때 적용) */}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-2">
              <span className="flex items-center gap-1.5">
                <Palette size={11} /> 아바타 색상 {avatarUrl && <span className="text-text-dim font-normal">(사진 사용 중)</span>}
              </span>
            </label>
            <div className={`flex gap-2 flex-wrap ${avatarUrl ? "opacity-40 pointer-events-none" : ""}`}>
              {AVATAR_COLORS_DISPLAY.map((c, idx) => (
                <button
                  key={idx}
                  onClick={() => setAvatarColor(idx)}
                  title={c.label}
                  className={`w-8 h-8 rounded-full ${c.dot} transition-all ${
                    avatarColor === idx
                      ? "ring-2 ring-offset-2 ring-offset-bg-card ring-white/60 scale-110"
                      : "opacity-50 hover:opacity-100 hover:scale-105"
                  }`}
                />
              ))}
            </div>
          </div>

          {/* 소개 */}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1.5">소개</label>
            <textarea
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              placeholder="간단한 자기소개를 입력하세요"
              maxLength={200}
              rows={3}
              className="w-full px-3 py-2.5 bg-bg-elevated border border-border rounded-xl text-sm text-text-primary placeholder:text-text-dim focus:outline-none focus:border-accent-blue/50 resize-none transition-colors"
            />
            <p className="text-2xs text-text-dim mt-1">{bio.length}/200</p>
          </div>

          {error && <p className="text-xs text-accent-red">{error}</p>}

          <button
            onClick={() => updateMutation.mutate()}
            disabled={updateMutation.isPending}
            className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-accent-blue text-white text-sm font-semibold hover:bg-accent-blue/90 active:scale-[0.98] disabled:opacity-50 transition-all"
          >
            <Save size={14} />
            {updateMutation.isPending ? "저장 중..." : saved ? "저장됐습니다!" : "저장하기"}
          </button>
        </div>
      )}

      {/* 내 포트폴리오 차트 */}
      {pfForChart.length > 0 && pfForChart.some((pf: any) => pf.items.length > 0) && (
        <PortfolioChart portfolios={pfForChart} exchangeRate={exchangeRate} title="내 포트폴리오" />
      )}

      {/* 포트폴리오 공개 설정 */}
      {portfolios && portfolios.length > 0 && (
        <div className="bg-bg-card border border-border rounded-2xl p-5 flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <Globe size={14} className="text-accent-blue" />
            <h2 className="text-sm font-bold text-text-primary">포트폴리오 공개 설정</h2>
          </div>
          <p className="text-xs text-text-dim">공개된 포트폴리오는 다른 사용자가 내 프로필에서 볼 수 있습니다</p>
          <div className="flex flex-col gap-2">
            {portfolios.map((pf: any) => {
              const isPublic = visibilityMap[pf.id] ?? false;
              return (
                <div
                  key={pf.id}
                  className="flex items-center justify-between py-2.5 px-3 bg-bg-elevated rounded-xl"
                >
                  <div className="flex items-center gap-2">
                    {isPublic ? (
                      <Globe size={13} className="text-accent-green" />
                    ) : (
                      <Lock size={13} className="text-text-dim" />
                    )}
                    <span className="text-sm text-text-primary">{pf.name}</span>
                  </div>
                  <button
                    onClick={() =>
                      visibilityMutation.mutate({ portfolioId: pf.id, isPublic: !isPublic })
                    }
                    disabled={visibilityMutation.isPending}
                    className={`relative w-10 h-5 rounded-full transition-colors ${
                      isPublic ? "bg-accent-blue" : "bg-text-dim/50 border border-transparent classic:bg-bg-card classic:border-border"
                    }`}
                  >
                    <span
                      className={`absolute top-0.5 w-4 h-4 rounded-full bg-white shadow transition-all ${
                        isPublic ? "left-5" : "left-0.5"
                      }`}
                    />
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 최근 활동 */}
      {activity && (
        <div className="bg-bg-card border border-border rounded-2xl p-5 flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <FileText size={14} className="text-accent-blue" />
            <h2 className="text-sm font-bold text-text-primary">최근 활동</h2>
          </div>
          {!activity.items || activity.items.length === 0 ? (
            <p className="text-xs text-text-dim text-center py-4">활동 내역이 없습니다</p>
          ) : (
            <div className="flex flex-col divide-y divide-border/50">
              {activity.items.map((item: any, idx: number) => {
                const postId = item.type === "post" ? item.id : item.post_id;
                return (
                  <div key={idx} className="flex gap-3 py-2.5">
                    <span
                      className={`text-2xs font-bold px-1.5 py-0.5 rounded shrink-0 h-fit mt-0.5 ${
                        item.type === "post"
                          ? "bg-accent-blue/15 text-accent-blue"
                          : "bg-accent-purple/15 text-accent-purple"
                      }`}
                    >
                      {item.type === "post" ? "게시글" : "댓글"}
                    </span>
                    <div className="flex-1 min-w-0">
                      <button
                        onClick={() => openActivityPost(postId)}
                        onPointerEnter={() => 글미리받기(postId)}
                        onPointerDown={() => 글미리받기(postId)}
                        onFocus={() => 글미리받기(postId)}
                        className="text-sm text-text-secondary hover:text-accent-blue transition-colors line-clamp-2 break-words text-left w-full"
                      >
                        {item.type === "post" ? (item.title || item.body) : item.content}
                      </button>
                      <p className="text-2xs text-text-dim mt-0.5">{timeAgo(item.created_at)}</p>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      <계정보안 />

      {/* 되돌릴 수 없는 일이라 맨 아래에 둔다 */}
      <회원탈퇴 />
    </div>
  );
}
