<script lang="ts">
  let { value }: { value: number } = $props();
  const doubled: string = $derived(value * 2);
</script>

<p>{doubled}</p>
