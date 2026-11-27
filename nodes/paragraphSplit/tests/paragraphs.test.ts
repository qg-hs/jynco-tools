import { expect, test } from "bun:test";
import { buildTextNodes, splitParagraphs, textNodeType } from "../src/paragraphs";

test("normalizes line endings and preserves paragraph text", () => {
  expect(splitParagraphs("\uFEFF\r\n标题  \r\n正文\r\n \t\r\n  下一段\r\n")).toEqual(["标题  \n正文", "  下一段"]);
  expect(splitParagraphs("  \n\t")).toEqual([]);
});

test("keeps blank lines within fenced code, including unclosed fences", () => {
  const tick = String.fromCharCode(96);
  const fenced = [tick.repeat(4) + "ts", tick.repeat(3), "", "value", tick.repeat(4)].join("\n");
  expect(splitParagraphs(`开始\n\n${fenced}\n\n结束`)).toEqual(["开始", fenced, "结束"]);
  expect(splitParagraphs("~~~md\n示例\n\n    续")).toEqual(["~~~md\n示例\n\n    续"]);
});

test("rejects oversize requests without partial results", () => {
  expect(() => splitParagraphs("x".repeat(200_001))).toThrow("20 万");
  expect(splitParagraphs(Array(40).fill("段").join("\n\n"))).toHaveLength(40);
  expect(() => splitParagraphs(Array(41).fill("段").join("\n\n"))).toThrow("40 段");
});

test("emits native text snapshots without overlapping a neighboring node", () => {
  const origin = { x: 10, y: 40, width: 300, height: 220 };
  const blocked = { x: 390, y: 50, width: 350, height: 300 };
  let sequence = 0;
  const result = buildTextNodes(["甲", "乙", "丙"], origin, [blocked], () => `node-${++sequence}`);
  expect(new Set(result.map(node => node.id)).size).toBe(3);
  expect(result.map(node => node.type)).toEqual(Array(3).fill(textNodeType));
  expect(result.map(node => node.data.textSnapshot)).toEqual(["甲", "乙", "丙"]);
  expect(result[0].position.y).toBeGreaterThanOrEqual(blocked.y + blocked.height);
  expect(result[1].position.x).toBeGreaterThan(result[0].position.x);
  expect(result[2].position.y).toBeGreaterThan(result[0].position.y);
  expect(buildTextNodes([], origin, [])).toEqual([]);
});
