import { useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import api from "@/api/client";
import { useAuthStore } from "@/store/authStore";
import { use문서제목 } from "@/hooks/useDocumentTitle";

interface ExchangeResponse {
  access_token: string;
  user_id: number;
  username: string;
  is_admin?: boolean;
}

export default function OAuthCallback() {
  use문서제목("로그인 중");
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const login = useAuthStore((s) => s.login);

  useEffect(() => {
    const code = params.get("code");
    if (!code) {
      navigate("/login?oauth_error=invalid_response", { replace: true });
      return;
    }
    api
      .post<ExchangeResponse>("/auth/oauth/exchange", { code })
      .then(({ data }) => {
        login(data.access_token, data.user_id, data.username, data.is_admin ?? false);
        navigate("/", { replace: true });
      })
      .catch(() => {
        navigate("/login?oauth_error=invalid_response", { replace: true });
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="min-h-screen flex items-center justify-center bg-bg-base">
      <div className="w-6 h-6 border-2 border-accent-blue border-t-transparent rounded-full animate-spin" />
    </div>
  );
}
