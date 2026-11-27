import { createNodeConfig } from "@jynco/nodes-scaffold";

export default createNodeConfig({
  name: "tailImageNode",
  displayName: "视频尾帧（景初版）",
  author: "qg-hs",
  github: "https://github.com/qg-hs/jynco-tools",
}, import.meta.url, { outDir: "dist", syncToData: false });
