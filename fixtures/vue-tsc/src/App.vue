<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ value: number }>();
const doubled = computed<number>(() => props.value * 2);
</script>

<template>
  <p>{{ doubled.toFixed(0) }}</p>
</template>
