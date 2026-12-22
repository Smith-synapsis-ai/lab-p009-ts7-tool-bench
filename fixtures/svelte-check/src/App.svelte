<script lang="ts">
  let { value }: { value: number } = $props();
  const doubled: number = $derived(value * 2);
</script>

<p>{doubled}</p>
