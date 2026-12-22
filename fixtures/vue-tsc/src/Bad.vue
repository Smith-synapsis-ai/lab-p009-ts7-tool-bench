<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ value: number }>();
const doubled = computed<number>(() => props.value * 2);
const wrong: string = doubled.value;
</script>

<template>
  <p>{{ wrong }}</p>
</template>
