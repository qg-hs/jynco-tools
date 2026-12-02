import type { BrowserFfmpegFactory, WorkspaceFiles } from "@vidora/nodes-scaffold/runtime";

const videoFormats = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv,ogg,asf";

export function isWorkspaceVideoPath(path: string) {
  return path.length > 0 && path.length <= 4096 && !/[\\:\x00-\x1f\x7f]/.test(path)
    && !path.startsWith("-") && path.split("/").every(part => part !== "" && part !== "." && part !== "..");
}

async function ensureDirectory(workspace: WorkspaceFiles, path: string) {
  try {
    await workspace.mkdir(path);
  } catch (error) {
    if ((error as { response?: { data?: { data?: { code?: string } } } })?.response?.data?.data?.code !== "EEXIST") throw error;
  }
}

export async function extractTailFrame(
  ffmpeg: BrowserFfmpegFactory, workspace: WorkspaceFiles,
  source: string, nodeId: string, signal: AbortSignal,
) {
  if (!isWorkspaceVideoPath(source)) throw new Error("仅支持工作区内的视频文件");
  if (!/^[a-zA-Z0-9_-]{1,128}$/.test(nodeId)) throw new Error("节点标识无效");
  signal.throwIfAborted();
  const directory = `assets/${nodeId}`;
  await ensureDirectory(workspace, "assets");
  await ensureDirectory(workspace, directory);
  const filename = `tail-${crypto.randomUUID()}.png`;
  const output = `${directory}/${filename}`;
  let complete = false;
  try {
    // Start near EOF. If audio outlasts the video stream, retry from the beginning.
    for (const nearEnd of [true, false]) {
      signal.throwIfAborted();
      const command = ffmpeg(source)
        .inputOptions("-protocol_whitelist", "file", "-format_whitelist", videoFormats);
      if (nearEnd) command.inputOptions("-sseof", "-2");
      command.noAudio().videoCodec("png").format("image2")
        .outputOptions("-map", "0:V:0", "-sn", "-dn", "-fps_mode", "passthrough",
          "-update", "1", "-atomic_writing", "1", "-compression_level", "1")
        .output(output);
      await new Promise<void>((resolve, reject) => {
        command.once("end", () => resolve()).once("error", reject).run();
      });
      signal.throwIfAborted();
      const exists = (await workspace.list(directory)).entries.some(entry => entry.type === "file" && entry.name === filename);
      signal.throwIfAborted();
      if (exists) {
        complete = true;
        return output;
      }
    }
    throw new Error("视频没有可读取的画面");
  } finally {
    if (!complete) await workspace.remove(output).catch(() => {});
  }
}
