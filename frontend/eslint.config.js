// 화면 코드 검사 — `npm run lint`. 타입 검사(`npm run typecheck`)가 못 잡는 것만 본다.
import tsParser from "@typescript-eslint/parser";
import tsPlugin from "@typescript-eslint/eslint-plugin";
import reactHooks from "eslint-plugin-react-hooks";

// 이 검사는 '대문자로 시작하는 이름' 만 화면 부품으로 본다. 우리 부품에는 한글 이름(예: 대화방화면)이 많아
// 멀쩡한 곳을 틀렸다고 한다 — 이름을 두고 하는 그 말만 빼고 나머지(조건문 안의 훅 등)는 그대로 본다
const 원래훅규칙 = reactHooks.rules["rules-of-hooks"];
const 훅규칙 = {
  ...원래훅규칙,
  create(context) {
    const report = (문제) => {
      if (!/is neither a React function component/.test(문제.message)) context.report(문제);
    };
    return 원래훅규칙.create(Object.create(context, { report: { value: report } }));
  },
};

export default [
  { ignores: ["dist/", "node_modules/", "public/"] },
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: { parser: tsParser, parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: {
      "@typescript-eslint": tsPlugin,
      "react-hooks": { ...reactHooks, rules: { ...reactHooks.rules, "rules-of-hooks": 훅규칙 } },
    },
    rules: {
      ...tsPlugin.configs.recommended.rules,
      // 안 쓰는 변수는 tsconfig 의 noUnusedLocals·noUnusedParameters 가 이미 막는다
      "@typescript-eslint/no-unused-vars": "off",
      // 서버·바깥에서 온 자료를 any 로 받는 곳이 많다 — 새로 쓰는 코드에서는 형을 적는다
      "@typescript-eslint/no-explicit-any": "off",
      // '조건 && 하기()' 처럼 짧게 쓴 곳을 막지 않는다
      "@typescript-eslint/no-unused-expressions": "off",
      // 훅을 조건문·반복문 안에서 부르면 화면이 통째로 깨진다
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  },
  {
    // 시험은 모듈을 그 자리에서 다시 읽으려고 require 를 쓴다
    files: ["src/**/__tests__/**"],
    rules: { "@typescript-eslint/no-require-imports": "off" },
  },
];
