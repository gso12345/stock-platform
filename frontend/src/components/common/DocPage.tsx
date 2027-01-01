/**
 * 글로 된 화면의 틀 — 이용약관 · 개인정보처리방침 · 계정 삭제 안내.
 *
 * 로그인하지 않아도 열리고, 앱의 틀(메뉴·검색) 밖에 있다. 스토어 심사와 검색 엔진이 주소로 바로 여는 곳이다.
 */
import { Link } from "react-router-dom";
import { BackButton } from "@/components/ui/BackButton";
import { use문서제목 } from "@/hooks/useDocumentTitle";
import { 앱이름 } from "@/constants/appName";

export interface 조항 {
  title: string;
  /** 줄바꿈을 그대로 보여 준다 */
  content: string;
  /** 글 아래 붙는 연결 */
  link?: { to: string; label: string };
}

/** 알린날·시행일 — 약관과 방침은 바뀌기 7일 전에 알린다고 적혀 있다. 고칠 때는 둘을 함께 바꾼다 */
export default function DocPage({ 제목, 알린날, 시행일, 조항들 }: { 제목: string; 알린날?: string; 시행일?: string; 조항들: 조항[] }) {
  use문서제목(제목);
  return (
    <div className="min-h-screen bg-bg-base px-4 py-8">
      <div className="max-w-2xl mx-auto">
        {/* 뒤로 — 글자 없이 화살표만(로그인과 같은 공용 단추) */}
        <BackButton className="mb-2" />

        <div className="bg-bg-card border border-border rounded-2xl p-6 md:p-8">
          <h1 className="text-xl font-bold text-text-primary mb-1">{제목}</h1>
          <p className="text-xs text-text-muted mb-8">{알린날 && 시행일 ? `알린 날 ${알린날} · 시행일 ${시행일}` : 앱이름}</p>

          <div className="flex flex-col gap-6">
            {조항들.map((s) => (
              <div key={s.title}>
                <h2 className="text-sm font-semibold text-text-primary mb-2">{s.title}</h2>
                <p className="text-xs text-text-secondary leading-relaxed whitespace-pre-line break-keep">{s.content}</p>
                {s.link && (
                  <Link to={s.link.to} className="inline-block mt-2 text-xs font-semibold text-accent-blue hover:underline">
                    {s.link.label}
                  </Link>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
