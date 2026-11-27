import { createNodeConfig } from "@jynco/nodes-scaffold";

export default createNodeConfig({
  name: "canvasNote",
  displayName: "便利贴（景初版）",
  author: "qg-hs",
  github: "https://github.com/qg-hs/jynco-tools",
}, import.meta.url, { outDir: "dist", syncToData: false });
