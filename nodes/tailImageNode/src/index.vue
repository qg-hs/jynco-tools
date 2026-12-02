<template>
  <nodeSkeleton v-bind="nodeProps">
    <div class="tailFrame nodrag nopan">
      <img v-if="preview" :src="preview" alt="提取的尾帧" />
      <p v-else>{{ source ? "点击提取最后一帧" : "请连接一个工作区视频" }}</p>
      <p v-if="message" class="message" role="status">{{ message }}</p>
      <button v-if="active" type="button" @click.stop="active.abort()">取消</button>
      <button v-else type="button" :disabled="!source" @click.stop="extract">提取尾帧</button>
    </div>
  </nodeSkeleton>
</template>

<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, watch } from "vue";
import { useVueFlow } from "@vidora/nodes-scaffold/flowCompat";
import { nodeSkeleton, useNode, useNodeInputs, type NodeHandle, type NodeOutput } from "@vidora/nodes-scaffold/runtime";
import { extractTailFrame, isWorkspaceVideoPath } from "./tailFrame";

defineOptions({
  inheritAttrs: false,
  handles: [
    { id: "video", type: "target", dataType: "VIDEO", label: "视频" },
    { id: "frame", type: "source", dataType: "IMAGE", label: "尾帧图片" },
  ] satisfies NodeHandle[],
});

const { id, node, nodeProps, outputs, files, nodeEvent, ffmpeg: loadFfmpeg } = useNode({
  label: "视频尾帧", outputs: { frame: undefined as Extract<NodeOutput, { dataType: "IMAGE" }> | undefined },
});
const flow = useVueFlow();
const inputs = useNodeInputs(flow);
const source = computed(() => {
  const values = inputs.getTargetValues(id, "video");
  const value = values[0];
  if (values.length !== 1 || value?.dataType !== "VIDEO" || !value.value || !isWorkspaceVideoPath(value.value.url)) return;
  return { path: value.value.url, key: JSON.stringify([value.source, value.sourceHandle, value.value.url]) };
});
const active = shallowRef<AbortController>();
const message = ref("");
const preview = files.useFileUrl(() => outputs.value.frame?.value, () => { message.value = "尾帧图片不可预览"; });

nodeEvent.on("canConnect", (connection, { edges }) => connection.target !== id || !edges.some(edge =>
  edge.target === id && edge.targetHandle === "video"
    && (edge.source !== connection.source || edge.sourceHandle !== connection.sourceHandle)));

watch(() => source.value?.key, next => {
  active.value?.abort();
  message.value = "";
  if (next !== (node.data as { tailSource?: string }).tailSource) {
    outputs.value.frame = undefined;
    flow.updateNodeData(id, { tailSource: "" });
  }
}, { flush: "sync" });
onScopeDispose(() => active.value?.abort());

async function extract() {
  const input = source.value;
  if (!input || active.value) return;
  const controller = active.value = new AbortController();
  const timeout = AbortSignal.timeout(90_000);
  const signal = AbortSignal.any([controller.signal, timeout]);
  message.value = "正在提取尾帧…";
  try {
    const workspace = files.getWorkspaceFiles();
    const ffmpeg = await loadFfmpeg(signal);
    const url = await extractTailFrame(ffmpeg, workspace, input.path, id, signal);
    if (signal.aborted || source.value?.key !== input.key) {
      await workspace.remove(url).catch(() => {});
      if (source.value?.key === input.key) message.value = "已取消";
      return;
    }
    flow.updateNodeData(id, { tailSource: input.key });
    outputs.value.frame = { dataType: "IMAGE", value: { url, mimeType: "image/png" } };
    message.value = "尾帧已保存";
  } catch (error) {
    if (source.value?.key !== input.key) return;
    message.value = controller.signal.aborted ? "已取消"
      : timeout.aborted ? "提取超时，请尝试较短的视频。"
      : error instanceof Error ? error.message : "提取尾帧失败";
  } finally {
    active.value = undefined;
  }
}
</script>

<style scoped>
.tailFrame { display: grid; gap: 8px; font-size: 0.875rem; }
.tailFrame p { margin: 0; overflow-wrap: anywhere; }
.tailFrame img { display: block; width: 100%; border-radius: 6px; }
.tailFrame button { padding: 5px 8px; color: var(--el-text-color-primary); background: var(--el-fill-color-light); border: 1px solid var(--el-border-color); border-radius: 6px; }
.tailFrame button:disabled { opacity: 0.55; }
.message { color: var(--el-text-color-secondary); }
</style>
