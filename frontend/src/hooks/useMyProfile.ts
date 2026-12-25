/**
 * 내 프로필(닉네임·아바타 색·프로필 사진).
 *
 * 피드와 종목 커뮤니티의 글 작성란은 각자 username을 해시해서 아바타 색을 정하고
 * 프로필 사진은 아예 무시하고 있었다. 그래서 같은 화면 안에서 내 아바타가 두 가지로
 * 보였다 — 내가 쓴 글에는 서버가 준 색·사진이, 바로 위 작성란에는 해시로 만든
 * 다른 색이 나왔다. 두 화면이 같은 출처를 쓰도록 하나로 모은다.
 */
import { useQuery } from "@tanstack/react-query";
import { communityApi } from "@/api/stocks";
import { useAuthStore } from "@/store/authStore";

export interface MyProfile {
  user_id: number;
  /** 로그인에 쓰는 아이디 — 본인만 받는다. 이름으로 보여 주지 않는다 */
  username: string;
  /** 다른 사람에게 보이는 이름 — 별명, 없으면 '투자자 12' */
  display_name: string;
  nickname: string | null;
  avatar_color: number;
  bio: string | null;
  avatar_url: string | null;
}

/** 별명이 없을 때 서버가 붙이는 이름(backend/app/core/names.py) — 별명을 지우며 미리 볼 때 쓴다 */
export const 번호이름 = (번호: number | null | undefined) => (번호 ? `투자자 ${번호}` : "나");

export function useMyProfile() {
  const { isLoggedIn } = useAuthStore();

  const { data } = useQuery<MyProfile>({
    queryKey: ["myProfile"],
    queryFn: communityApi.getMyProfile,
    enabled: isLoggedIn,
    staleTime: 5 * 60_000,
  });

  return {
    /** 글·댓글에 붙는 내 이름. 아직 못 받았으면 '나' */
    displayName: data?.display_name || data?.nickname || 번호이름(null),
    avatarColor: data?.avatar_color ?? 0,
    avatarUrl: data?.avatar_url ?? null,
    userId: data?.user_id,
  };
}
