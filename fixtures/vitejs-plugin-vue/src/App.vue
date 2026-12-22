<script setup lang="ts">
import type { AnswerProps } from "./types";

const props = defineProps<AnswerProps>();
</script>

<template>
  <p :class="{ strong: props.strong }">{{ props.label }}</p>
</template>
