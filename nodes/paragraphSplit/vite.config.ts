import { createNodeConfig } from "@jynco/nodes-scaffold";

export default createNodeConfig({
  name: "paragraphSplitNode",
  displayName: "段落拆分（景初版）",
  author: "qg-hs",
  github: "https://github.com/qg-hs/jynco-tools",
}, import.meta.url, { outDir: "dist", syncToData: false });
