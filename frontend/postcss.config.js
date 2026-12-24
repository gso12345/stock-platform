import autoprefixer from "autoprefixer";
import tailwindcss from "tailwindcss";

/**
 * 옛 브라우저(크롬 110·사파리 16.1 이하)에서도 반투명 색이 나오게 한다.
 *
 * color-mix() 를 모르는 브라우저는 그 색을 버린다 — 구분선이 검게 그어지고 꼬리표의 바탕이 사라졌다. 색 하나를
 * transparent 와 섞은 것은 그 색의 투명도를 낮춘 것과 같으므로, 빌드할 때 같은 뜻의 rgb(… / n%) 로 바꿔 적는다.
 * 그러려면 색이 숫자여야 해서 `--accent-blue: #3b82f6` 옆에 `--accent-blue-rgb: 59 130 246` 을 붙인다.
 *
 * 소스(tailwind.config.js·index.css)에는 그대로 color-mix 로 적는다. 화면 코드의 style 은 여기를 거치지 않으므로
 * 반투명이 필요하면 `rgb(var(--accent-blue-rgb) / 20%)` 처럼 붙여 둔 숫자를 바로 쓴다.
 */
export const 옛브라우저색 = () => {
  const 숫자로 = (글) => {
    const 색 = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(글.trim())?.[1];
    if (!색) return null;
    const 여섯 = 색.length === 3 ? 색.replace(/./g, "$&$&") : 색;
    return [0, 2, 4].map((i) => parseInt(여섯.slice(i, i + 2), 16)).join(" ");
  };
  const 다른색 = (글) => /^var\((--[\w-]+)\)$/.exec(글.trim())?.[1];

  return {
    postcssPlugin: "old-browser-colors",
    OnceExit(root) {
      const 적은곳 = new Map();
      root.walkDecls(/^--(?!tw-)/, (줄) => {
        적은곳.set(줄.prop, [...(적은곳.get(줄.prop) ?? []), 줄]);
      });
      /* 테마마다 다시 적는 색이라, 적은 곳 모두에서 숫자가 될 때만 바꾼다 */
      const 숫자되나 = (이름, 지나온 = []) =>
        적은곳.has(이름) && !지나온.includes(이름) && 적은곳.get(이름).every((줄) =>
          숫자로(줄.value) || 숫자되나(다른색(줄.value), [...지나온, 이름]));

      const 되는것 = new Set([...적은곳.keys()].filter((이름) => 숫자되나(이름)));
      for (const 이름 of 되는것)
        for (const 줄 of 적은곳.get(이름))
          줄.cloneAfter({ prop: `${이름}-rgb`, value: 숫자로(줄.value) ?? `var(${다른색(줄.value)}-rgb)` });

      root.walkDecls((줄) => {
        if (!줄.value.includes("color-mix(")) return;
        줄.value = 줄.value.replace(
          /color-mix\(\s*in srgb,\s*var\((--[\w-]+)\)\s+([\d.]+)%,\s*transparent\)/g,
          (그대로, 이름, 비율) => (되는것.has(이름) ? `rgb(var(${이름}-rgb) / ${+(+비율).toFixed(2)}%)` : 그대로),
        );
      });
    },
  };
};
export default { plugins: [tailwindcss(), 옛브라우저색(), autoprefixer()] };
