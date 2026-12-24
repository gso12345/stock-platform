import { useState, useMemo, useCallback } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, MessageCircle, Ban, UserX } from "lucide-react";
import { communityApi, portfolioApi, dashboardApi, watchlistApi } from "@/api/stocks";
import { dmApi, dm열쇠 } from "@/api/dm";
import { useAuthStore } from "@/store/authStore";
import 글메뉴 from "@/components/community/PostMenu";
import { use확인, use알림 } from "@/hooks/useDialogs";
import { usePricesStream } from "@/hooks/useWebSocket";
import { mergeEffectivePrices, indexPricesBySymbol, lookupPrice } from "@/utils/prices";
import PortfolioChart from "@/components/portfolio/PortfolioChart";
import { Modal } from "@/components/ui";
import { timeAgo } from "@/utils/formatters";
import { 시세갱신주기 } from "@/hooks/useLivePrices";
import { 공개시세열쇠, 시세대상 } from "@/constants/portfolioQuery";
import { use문서제목 } from "@/hooks/useDocumentTitle";

const AVATAR_COLORS = [
  "bg-accent-blue/20 text-accent-blue border-accent-blue/30",
  "bg-accent-purple/20 text-accent-purple border-accent-purple/30",
  "bg-accent-green/20 text-accent-green border-accent-green/30",
  "bg-accent-yellow/20 text-accent-yellow border-accent-yellow/30",
  "bg-accent-red/20 text-accent-red border-accent-red/30",
  "bg-accent-cyan/20 text-accent-cyan border-accent-cyan/30",
  "bg-accent-purple/20 text-accent-purple border-accent-purple/30",
  "bg-accent-orange/20 text-accent-orange border-accent-orange/30",
];


type FollowModalType = "followers" | "following" | null;

interface FollowUser {
  user_id: number;
  username: string;
  nickname: string | null;
  avatar_color: number;
}

export default function UserProfile() {
  const { userId: userIdStr } = useParams<{ userId: string }>();
  const userId = Number(userIdStr);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isLoggedIn } = useAuthStore();
  const [followModal, setFollowModal] = useState<FollowModalType>(null);
  const [대화여는중, set대화여는중] = useState(false);
  const { 묻기: 확인묻기, 화면: 확인화면 } = use확인();
  const { 보이기, 화면: 알림화면 } = use알림();

  const { data: profile, isLoading, isError, isFetching } = useQuery({
    queryKey: ["userPublicProfile", userId],
    queryFn: () => communityApi.getUserPublicProfile(userId),
    enabled: !!userId,
    staleTime: 120_000,
  });
  /* 탭 제목 — 아래의 '불러오는 중'·'없는 사용자' 갈림보다 먼저(훅은 늘 같은 차례로 불려야 한다) */
  use문서제목(profile ? `${profile.nickname || profile.username}님의 프로필` : null);

  const { data: activity } = useQuery({
    queryKey: ["userActivity", userId],
    queryFn: () => communityApi.getUserActivity(userId),
    enabled: !!userId,
    staleTime: 120_000,
  });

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

  const { data: followersData } = useQuery({
    queryKey: ["userFollowers", userId],
    queryFn: () => communityApi.getFollowers(userId),
    enabled: followModal === "followers",
  });

  const { data: followingData } = useQuery({
    queryKey: ["userFollowing", userId],
    queryFn: () => communityApi.getFollowing(userId),
    enabled: followModal === "following",
  });

  const { data: publicPortfolios } = useQuery({
    queryKey: ["publicPortfolios", userId],
    /* 목록을 받으면서 **이미 받아 둔 시세**를 같이 가져와, 아래 시세
       조회의 서랍에 미리 꽂아 둔다. 안 그러면 목록이 온 **뒤에야**
       무엇의 시세를 물어볼지 알아서 왕복이 두 번이고, 그 사이 평가금액과
       비중이 통째로 빈칸이다 — 내 자산에서 없앤 것과 같은 대기다. */
    queryFn: () => portfolioApi.getPublicPortfoliosWithPrices(userId).then((받은것) => {
      const 목록 = Array.isArray(받은것) ? 받은것 : (받은것?.portfolios ?? []);
      const 시세 = Array.isArray(받은것) ? [] : (받은것?.prices ?? []);
      if (Array.isArray(시세) && 시세.length > 0) {
        const 종목들 = (목록 as any[]).flatMap((pf: any) => pf.items ?? []);
        const 열쇠 = 공개시세열쇠(userId, 종목들);
        /* 낡은 것으로 표시해 꽂는다 — 지금 시각으로 넣으면 신선하다고
           보고 새로 안 받아, 서버 캐시의 옛 시세가 눌러앉는다.
           비어 있을 때만 꽂는다 — 화면에 있는 실시간 값을 밀어내지 않는다. */
        if (qc.getQueryData(열쇠) == null) qc.setQueryData(열쇠, 시세, { updatedAt: 1 });
      }
      return 목록;
    }),
    enabled: !!userId,
    staleTime: 120_000,
  });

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

  // 현금 제외한 가격 조회 가능 종목 추출
  const priceableItems = useMemo(() => {
    if (!publicPortfolios) return [];
    return 시세대상((publicPortfolios as any[]).flatMap((pf: any) => pf.items ?? []));
  }, [publicPortfolios]);

  // HTTP 배치 가격 (1분 주기 갱신)
  const { data: batchPrices } = useQuery({
    /* 이름표는 공개시세열쇠() 한 군데서만 만든다 — 위에서 꽂는 쪽과
       한 글자라도 다르면 서랍이 갈려서, 미리 꽂은 것이 그냥 버려진다 */
    queryKey: 공개시세열쇠(userId, (publicPortfolios as any[] | undefined)?.flatMap((pf: any) => pf.items ?? []) ?? []),
    queryFn: () => watchlistApi.getPrices(
      priceableItems.map((i: any) => i.symbol),
      priceableItems.map((i: any) => i.market),
    ),
    enabled: priceableItems.length > 0,
    staleTime: 60_000,
    /* 장이 닫혀 있으면 종가라 값이 안 변한다. 예전에는 장 상태를 안 보고
       늘 60초마다 물었다 — 주말 내내, 밤새도록 같은 값을 받으려고
       1분에 한 번씩 왕복했다 */
    refetchInterval: 시세갱신주기(priceableItems.map((i: any) => i.market)),
  });

  // WebSocket 실시간 가격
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

  // item.id → 현재가 맵 (배열 순서가 아닌 심볼로 매칭)
  const priceBySymbol = useMemo(() => indexPricesBySymbol(effectivePrices), [effectivePrices]);
  const priceMap = useMemo(() => {
    const map: Record<number, number> = {};
    priceableItems.forEach((item: any) => {
      const d = lookupPrice(priceBySymbol, item.symbol);
      if (d?.price != null) map[item.id] = d.price;
    });
    return map;
  }, [priceableItems, priceBySymbol]);

  // 실시간 평가금액 적용된 포트폴리오
  const enrichedPortfolios = useMemo(() => {
    if (!publicPortfolios) return [];
    return (publicPortfolios as any[]).map((pf: any) => ({
      ...pf,
      items: (pf.items ?? []).map((i: any) => {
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
  }, [publicPortfolios, priceMap, exchangeRate]);

  const followMutation = useMutation({
    mutationFn: () => communityApi.toggleFollow(userId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["userPublicProfile", userId] });
    },
  });

  if (isLoading || (isFetching && !profile)) {
    return (
      <div className="max-w-2xl mx-auto py-6 flex flex-col gap-4">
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
        <p className="text-xs text-text-dim text-center">서버 연결 중... (재시도 중)</p>
      </div>
    );
  }

  if (isError || !profile) {
    return (
      <div className="max-w-2xl mx-auto py-10 flex flex-col items-center gap-3 text-text-dim">
        <AlertCircle size={32} className="opacity-30" />
        <p className="text-sm">프로필을 불러올 수 없습니다</p>
        <p className="text-xs text-text-dim">서버가 응답하지 않거나 존재하지 않는 사용자입니다</p>
        <button onClick={() => navigate(-1)} className="text-xs text-accent-blue hover:underline mt-1">
          돌아가기
        </button>
      </div>
    );
  }

  const avatarCls = AVATAR_COLORS[(profile.avatar_color ?? 0) % AVATAR_COLORS.length];
  const displayName = profile.nickname || profile.username;
  const isMe = profile.is_me;
  const isFollowing = profile.is_following;

  const handleFollowClick = () => {
    if (!isLoggedIn) {
      navigate("/login");
      return;
    }
    followMutation.mutate();
  };

  /* 메시지 — 이 사람과의 대화방으로(없으면 서버가 만든다). 사용자: "상대방이랑 채팅도 할 수 있도록 해줘" */
  const 메시지열기 = async () => {
    if (!isLoggedIn) {
      navigate("/login");
      return;
    }
    set대화여는중(true);
    try {
      const { id } = await dmApi.openThread(userId);
      navigate(`/messages/${id}`);
    } catch (e: any) {
      const 코드 = e?.response?.status;
      보이기(코드 === 403 ? "커뮤니티 이용이 제한된 계정은 메시지를 보낼 수 없어요"
        : 코드 === 429 ? "대화를 너무 자주 열고 있어요. 잠시 뒤 다시 해 주세요"
        : "대화를 열지 못했어요", "error");
    } finally {
      set대화여는중(false);
    }
  };

  /* 차단 — 서로 메시지를 못 보낸다. 상대에게는 알리지 않는다 */
  const 차단바뀜 = () => {
    qc.invalidateQueries({ queryKey: ["userPublicProfile", userId] });
    qc.invalidateQueries({ queryKey: dm열쇠.차단 });
    qc.invalidateQueries({ queryKey: ["dmThread"] });
  };
  const 차단하기 = () => 확인묻기({
    title: `${displayName}님을 차단할까요?`,
    message: "차단하면 서로 메시지를 보낼 수 없어요. 상대에게는 알리지 않아요. "
      + "메시지 목록의 '차단한 사람' 에서 풀 수 있어요.",
    확인글: "차단",
    onConfirm: async () => {
      try {
        await dmApi.block(userId);
        차단바뀜();
        보이기("차단했어요", "success");
      } catch {
        보이기("차단하지 못했어요", "error");
      }
    },
  });
  const 차단풀기 = async () => {
    try {
      await dmApi.unblock(userId);
      차단바뀜();
      보이기("차단을 풀었어요", "success");
    } catch {
      보이기("차단을 풀지 못했어요", "error");
    }
  };

  const modalUsers: FollowUser[] =
    followModal === "followers" ? (followersData ?? []) : (followingData ?? []);

  return (
    <div className="max-w-2xl mx-auto py-6 flex flex-col gap-5">
      {/* 프로필 카드 */}
      <div className="bg-bg-card border border-border rounded-2xl p-6 flex flex-col gap-4">
        <div className="flex gap-4 items-start">
          {/* 아바타 */}
          {profile.avatar_url ? (
            <img src={profile.avatar_url} alt={displayName}
              className="w-20 h-20 rounded-full object-cover border-2 border-border shrink-0" />
          ) : (
            <div className={`w-20 h-20 rounded-full border-2 flex items-center justify-center font-bold text-3xl shrink-0 ${avatarCls}`}>
              {displayName[0]?.toUpperCase()}
            </div>
          )}

          {/* 정보 */}
          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-2 flex-wrap">
              <div>
                <h1 className="text-xl font-bold text-text-primary">{displayName}</h1>
                <p className="text-sm text-text-dim">@{profile.username}</p>
              </div>
              {isMe ? (
                <Link
                  to="/mypage"
                  className="px-4 py-1.5 text-sm font-semibold rounded-xl border border-border text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-all"
                >
                  프로필 편집
                </Link>
              ) : (
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={handleFollowClick}
                    disabled={followMutation.isPending}
                    className={`px-4 py-1.5 text-sm font-semibold rounded-xl transition-all disabled:opacity-50 ${
                      isFollowing
                        ? "border border-border text-text-secondary hover:border-accent-red/50 hover:text-accent-red"
                        : "bg-accent-blue text-white hover:bg-accent-blue/90"
                    }`}
                  >
                    {isFollowing ? "팔로잉" : "팔로우"}
                  </button>
                  <button
                    onClick={() => void 메시지열기()}
                    disabled={대화여는중}
                    className="flex items-center gap-1 px-3 py-1.5 text-sm font-semibold rounded-xl border border-border text-text-secondary hover:border-accent-blue/50 hover:text-accent-blue transition-all disabled:opacity-50"
                  >
                    <MessageCircle size={14} />
                    메시지
                  </button>
                  {isLoggedIn && (
                    <글메뉴 이름="사용자 메뉴" 크기={20} className="ml-0.5"
                      항목들={[profile.i_blocked
                        ? { 이름: "차단 풀기", 아이콘: UserX, 누르면: () => void 차단풀기() }
                        : { 이름: "차단하기", 아이콘: Ban, 위험: true, 누르면: 차단하기 }]} />
                  )}
                </div>
              )}
            </div>

            {profile.bio && (
              <p className="text-sm text-text-secondary mt-2 leading-relaxed">{profile.bio}</p>
            )}

            {/* 통계 */}
            <div className="flex items-center gap-5 mt-3">
              <button
                onClick={() => setFollowModal("followers")}
                className="flex flex-col items-center hover:text-accent-blue transition-colors group"
              >
                <span className="text-base font-bold text-text-primary group-hover:text-accent-blue">
                  {profile.follower_count}
                </span>
                <span className="text-xs text-text-dim">팔로워</span>
              </button>
              <button
                onClick={() => setFollowModal("following")}
                className="flex flex-col items-center hover:text-accent-blue transition-colors group"
              >
                <span className="text-base font-bold text-text-primary group-hover:text-accent-blue">
                  {profile.following_count}
                </span>
                <span className="text-xs text-text-dim">팔로잉</span>
              </button>
              <div className="flex flex-col items-center">
                <span className="text-base font-bold text-text-primary">{profile.post_count}</span>
                <span className="text-xs text-text-dim">게시글</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 공개 포트폴리오 (실시간 가격 연동) */}
      {enrichedPortfolios.length > 0 && (
        <PortfolioChart portfolios={enrichedPortfolios} exchangeRate={exchangeRate} title="공개 포트폴리오" />
      )}

      {/* 최근 활동 */}
      <div className="bg-bg-card border border-border rounded-2xl p-5 flex flex-col gap-3">
        <h2 className="text-sm font-bold text-text-primary">최근 활동</h2>
        {!activity?.items || activity.items.length === 0 ? (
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
                    {item.market && item.symbol && (
                      <span className="text-2xs text-text-dim">
                        {item.market} · {item.symbol}
                      </span>
                    )}
                    <p className="text-2xs text-text-dim mt-0.5">{timeAgo(item.created_at)}</p>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 팔로워/팔로잉 모달 */}
      {followModal && (
        // 공용 창 — 휴대폰에서는 아래에서 올라오는 시트, PC 는 가운데 창
        <Modal 시트 maxWidth="max-w-sm" backdropOpacity={70} onClose={() => setFollowModal(null)}>
            <div className="flex items-center justify-between px-5 py-4 border-b border-border">
              <h3 className="text-sm font-bold text-text-primary">
                {followModal === "followers" ? "팔로워" : "팔로잉"}
              </h3>
              {/* 글자 '×' 를 쓰고 있었다. 눈으로는 닫기 표시로 보이지만
                  화면 읽어주는 기능은 이것을 "곱하기" 로 읽는다.
                  보이는 것은 그대로 두고 읽히는 이름만 붙인다. */}
              <button
                onClick={() => setFollowModal(null)}
                aria-label="닫기"
                className="text-text-muted hover:text-text-primary transition-colors w-6 h-6 flex items-center justify-center text-lg"
              >
                <span aria-hidden="true">×</span>
              </button>
            </div>
            <div className="px-4 py-3 max-h-80 overflow-y-auto flex flex-col gap-1">
              {modalUsers.length === 0 ? (
                <p className="text-xs text-text-dim text-center py-4">
                  {followModal === "followers"
                    ? "팔로워가 없습니다"
                    : "팔로잉하는 유저가 없습니다"}
                </p>
              ) : (
                modalUsers.map((u) => {
                  const cls = AVATAR_COLORS[(u.avatar_color ?? 0) % AVATAR_COLORS.length];
                  const name = u.nickname || u.username;
                  return (
                    <Link
                      key={u.user_id}
                      to={`/profile/${u.user_id}`}
                      onClick={() => setFollowModal(null)}
                      className="flex items-center gap-3 py-2 hover:bg-bg-elevated rounded-xl px-2 transition-colors"
                    >
                      <div
                        className={`w-9 h-9 rounded-full border flex items-center justify-center font-bold text-sm shrink-0 ${cls}`}
                      >
                        {name[0]?.toUpperCase()}
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-text-primary">{name}</p>
                        <p className="text-xs text-text-dim">@{u.username}</p>
                      </div>
                    </Link>
                  );
                })
              )}
            </div>
        </Modal>
      )}
      {확인화면}
      {알림화면}
    </div>
  );
}
