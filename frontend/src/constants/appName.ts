/**
 * 서비스 이름 — 화면, 탭 제목, 공유 미리보기, 검색 결과가 모두 여기서 가져간다.
 *
 * 이 파일을 읽지 못하는 세 곳에는 같은 이름이 따로 적혀 있다: public/manifest.json, android/gradle.properties,
 * backend/app/services/fundamentals/sec_frames.py. 하나라도 다르면 src/__tests__/appName.test.ts 가 알린다.
 * 이름을 바꾸면 그림(시작 화면·공유 미리보기)도 scripts/make-app-images.mjs 로 다시 그린다.
 */
export const 앱이름 = "Integral";

/** 한글로 찾는 사람을 위한 이름 — 검색 결과의 제목·설명과 약관에만 쓴다. 화면에는 영어 이름만 보인다 */
export const 앱이름한글 = "인테그랄";
