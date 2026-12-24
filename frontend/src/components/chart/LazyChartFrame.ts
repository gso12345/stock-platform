/** 차트틀을 쓸 때 받는 꼴 — 결과가 나와야 그래프가 보이는 화면이 쓴다. 부르는 쪽에서 <Suspense> 로 감싼다. */
import { lazy } from "react";

export const 차트틀 = lazy(() => import("@/components/chart/ChartFrame"));
