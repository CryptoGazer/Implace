"use client";

import dynamic from "next/dynamic";

// Canvas, WebGL and requestAnimationFrame, like the counter: browser only.
export const LabLoader = dynamic(() => import("./lab").then((m) => m.Lab), { ssr: false });
