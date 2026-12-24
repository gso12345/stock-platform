/** 비밀번호 규칙 — 가입 화면과 비밀번호 바꾸기가 같이 쓴다. 서버(routes/auth.py 의 _비밀번호검사)와 같다. */
export const 비밀번호규칙말 = "비밀번호는 영문자, 숫자, 특수문자를 모두 포함하여 8자 이상이어야 합니다.";

export function 비밀번호맞나(v: string): boolean {
  return v.length >= 8 && /[A-Za-z]/.test(v) && /\d/.test(v) && /[^A-Za-z0-9]/.test(v);
}
