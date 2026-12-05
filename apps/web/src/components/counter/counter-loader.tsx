"use client";

import dynamic from "next/dynamic";

// Canvas, WebGL and requestAnimationFrame: the counter renders in the browser only.
export const CounterLoader = dynamic(() => import("./counter").then((m) => m.Counter), { ssr: false });
