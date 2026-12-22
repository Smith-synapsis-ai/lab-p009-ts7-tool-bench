<script lang="ts">
  import { double } from "./double";

  let { value }: { value: number } = $props();
</script>

<p>{double(value)}</p>
