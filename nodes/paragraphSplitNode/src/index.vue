<template>
  <nodeSkeleton v-bind="nodeProps">
    <div class="splitPanel nodrag nopan">
      <p v-if="!source">请连接一个文本输出</p>
      <button type="button" :disabled="!source" @click.stop="previewSplit">预览拆分</button>
      <template v-if="preview">
        <p>{{ preview.paragraphs.length }} 段 · 以下展示前 4 段</p>
        <ol>
          <li v-for="(paragraph, index) in preview.paragraphs.slice(0, 4)" :key="index">{{ paragraph.length > 180 ? paragraph.slice(0, 180) + "…" : paragraph }}</li>
        </ol>
        <button type="button" @click.stop="createTextNodes">创建文本节点</button>
      </template>
      <p v-if="message" role="status">{{ message }}</p>
    </div>
  </nodeSkeleton>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, watch } from "vue";
import { useVueFlow } from "@vidora/nodes-scaffold/flowCompat";
import { nodeSkeleton, useNode, useNodeInputs, type NodeHandle } from "@vidora/nodes-scaffold/runtime";
import { buildTextNodes, splitParagraphs, textNodeType } from "./paragraphs";

defineOptions({
  inheritAttrs: false,
  handles: [{ id: "text", type: "target", dataType: "STRING", label: "文本" }] satisfies NodeHandle[],
});

const { id, node, nodeProps, nodeEvent } = useNode({ label: "段落拆分" });
const flow = useVueFlow();
const inputs = useNodeInputs(flow);
const source = computed(() => {
  const values = inputs.getTargetValues(id, "text");
  const input = values[0];
  if (values.length !== 1 || input?.dataType !== "STRING" || typeof input.value !== "string" || !input.value) return;
  return { key: JSON.stringify([input.source, input.sourceHandle]), text: input.value };
});
const preview = shallowRef<{ key: string; text: string; paragraphs: string[] }>();
const message = ref("");

nodeEvent.on("canConnect", (connection, { edges }) => connection.target !== id || !edges.some(edge =>
  edge.target === id && edge.targetHandle === "text"
    && (edge.source !== connection.source || edge.sourceHandle !== connection.sourceHandle)));
watch([() => source.value?.key, () => source.value?.text], () => {
  if (!preview.value) return;
  preview.value = undefined;
  message.value = "上游文本已变化，请重新预览";
}, { flush: "sync" });

function previewSplit() {
  if (!source.value) return;
  message.value = "";
  preview.value = undefined;
  try {
    const paragraphs = splitParagraphs(source.value.text);
    if (!paragraphs.length) throw new Error("没有可拆分的文本");
    preview.value = { ...source.value, paragraphs };
  } catch (error) {
    message.value = error instanceof Error ? error.message : "无法拆分文本";
  }
}

function createTextNodes() {
  const current = preview.value;
  if (!current || source.value?.key !== current.key || source.value.text !== current.text) return;
  if (flow.findNode(id) !== node || !flow.nodeTypes?.value?.[textNodeType]) {
    message.value = "请在当前画布启用并加载维景内置文本节点";
    return;
  }
  preview.value = undefined;
  const box = (item: typeof node) => ({
    x: item.computedPosition.x, y: item.computedPosition.y,
    width: item.dimensions.width || 320, height: item.dimensions.height || 220,
  });
  const nodes = buildTextNodes(current.paragraphs, box(node), flow.getNodes.value.map(box));
  try {
    // The built-in text node owns creation of its workspace document from textSnapshot.
    flow.addNodes(nodes);
    message.value = `已创建 ${nodes.length} 个文本节点`;
  } catch (error) {
    flow.removeNodes(nodes.map(item => item.id).filter(nodeId => Boolean(flow.findNode(nodeId))), true, false);
    preview.value = current;
    message.value = error instanceof Error ? error.message : "未能创建文本节点";
  }
}
</script>

<style scoped>
.splitPanel { display: grid; gap: 8px; font-size: 0.875rem; }
.splitPanel p { margin: 0; overflow-wrap: anywhere; }
.splitPanel ol { display: grid; gap: 6px; margin: 0; padding-left: 20px; }
.splitPanel li { max-height: 3em; overflow: hidden; white-space: pre-wrap; overflow-wrap: anywhere; }
.splitPanel button { padding: 5px 8px; color: var(--el-text-color-primary); background: var(--el-fill-color-light); border: 1px solid var(--el-border-color); border-radius: 6px; }
.splitPanel button:disabled { opacity: 0.55; }
</style>
