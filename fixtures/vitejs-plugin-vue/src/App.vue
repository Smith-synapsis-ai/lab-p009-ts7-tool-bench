<script setup lang="ts">
import type { AnswerProps } from "./types";

const props = defineProps<AnswerProps>();
</script>

<template>
  <p>{{ props.label }} {{ props.value * 2 }}</p>
</template>
