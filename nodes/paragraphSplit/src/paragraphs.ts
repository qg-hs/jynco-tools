const maxTextLength = 200_000;
const maxParagraphs = 40;
const fencePattern = /^ *(\x60{3,}|~{3,})(.*)$/;

export function splitParagraphs(text: string): string[] {
  if (text.length > maxTextLength) throw new Error("文本超过 20 万字符，请分批处理");
  const lines = text.replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n").split("\n");
  const paragraphs: string[] = [];
  let pending: string[] = [];
  let fence = "";

  const flush = () => {
    if (!pending.length) return;
    if (paragraphs.length >= maxParagraphs) throw new Error("超过 40 段，请分批处理");
    paragraphs.push(pending.join("\n"));
    pending = [];
  };

  for (const line of lines) {
    const marker = fencePattern.exec(line);
    if (fence) {
      pending.push(line);
      if (marker && marker[1][0] === fence[0] && marker[1].length >= fence.length && !marker[2].trim()) fence = "";
    } else if (!line.trim()) {
      flush();
    } else {
      pending.push(line);
      if (marker && (marker[1][0] === "~" || !marker[2].includes("\x60"))) fence = marker[1];
    }
  }
  flush();
  return paragraphs;
}

export const textNodeType = "remote-textNode";
type Point = { x: number; y: number };
type Box = Point & { width: number; height: number };

export function buildTextNodes(paragraphs: string[], origin: Box, occupied: Box[], createId = () => crypto.randomUUID()) {
  if (!paragraphs.length) return [];
  const columns = Math.min(2, paragraphs.length);
  const width = 320;
  const height = 220;
  const gap = 32;
  const totalWidth = columns * width + (columns - 1) * gap;
  const totalHeight = Math.ceil(paragraphs.length / columns) * (height + gap) - gap;
  const x = origin.x + origin.width + 64;
  let y = origin.y;
  const adjacent = occupied.filter(box => box.x < x + totalWidth && box.x + box.width > x)
    .sort((a, b) => a.y - b.y);
  for (const box of adjacent) {
    if (box.y < y + totalHeight + gap && box.y + box.height + gap > y) y = box.y + box.height + gap;
  }
  return paragraphs.map((text, index) => ({
    id: createId(),
    type: textNodeType,
    position: { x: x + (index % columns) * (width + gap), y: y + Math.floor(index / columns) * (height + gap) },
    data: { label: `段落 ${String(index + 1).padStart(2, "0")}`, textSnapshot: text },
  }));
}
