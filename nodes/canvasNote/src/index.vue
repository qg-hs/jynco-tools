<template>
  <nodeSkeleton v-bind="nodeProps">
    <div class="note" :data-tone="tone">
      <textarea
        v-model="text"
        class="noteText nodrag nopan nowheel"
        aria-label="便利贴内容"
        placeholder="写点备忘…"
        maxlength="10000"
        @pointerdown.stop
        @keydown.stop />
      <div class="tones nodrag nopan" role="group" aria-label="便利贴颜色" @pointerdown.stop @keydown.stop>
        <button
          v-for="option in tones"
          :key="option.value"
          type="button"
          :data-tone="option.value"
          :aria-label="option.label"
          :aria-pressed="tone === option.value"
          @click.stop="tone = option.value" />
      </div>
    </div>
  </nodeSkeleton>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useVueFlow } from "@vidora/nodes-scaffold/flowCompat";
import { nodeSkeleton, useNode } from "@vidora/nodes-scaffold/runtime";

defineOptions({ inheritAttrs: false });

const tones = [
  { value: "amber", label: "暖黄" },
  { value: "mint", label: "浅绿" },
  { value: "sky", label: "浅蓝" },
  { value: "rose", label: "浅粉" },
] as const;
type Tone = typeof tones[number]["value"];
type NoteData = { noteText?: unknown; noteTone?: unknown };

const { id, node, nodeProps } = useNode({ label: "便利贴" });
const { updateNodeData } = useVueFlow();
const data = computed(() => node.data as NoteData);
const text = computed({
  get: () => typeof data.value.noteText === "string" ? data.value.noteText : "",
  set: (value: string) => updateNodeData(id, { noteText: value.slice(0, 10000) }),
});
const tone = computed<Tone>({
  get: () => tones.find(option => option.value === data.value.noteTone)?.value ?? "amber",
  set: value => updateNodeData(id, { noteTone: value }),
});
</script>

<style scoped>
.note { min-width: 210px; width: 100%; padding: 10px; border-radius: 8px; background: var(--noteColor); color: #201c18; }
[data-tone="amber"] { --noteColor: #f8e19a; }
[data-tone="mint"] { --noteColor: #cef0cb; }
[data-tone="sky"] { --noteColor: #c8e6fc; }
[data-tone="rose"] { --noteColor: #f6d2dd; }
.noteText { display: block; width: 100%; min-height: 92px; border: 0; background: transparent; color: inherit; font: inherit; line-height: 1.5; resize: vertical; }
.noteText::placeholder { color: #5f4c3d; }
.tones { display: flex; gap: 8px; padding-top: 8px; }
.tones button { width: 23px; height: 23px; padding: 0; border: 1px solid #40362f; border-radius: 50%; background: var(--noteColor); cursor: pointer; }
.tones button[aria-pressed="true"] { outline: 2px solid #40362f; outline-offset: 2px; }
</style>
