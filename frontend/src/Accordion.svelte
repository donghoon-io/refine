<script>
	import { slide } from "svelte/transition";
	import { getCitation, formatDOI, getDOIUrl } from "./utils.js";

	export let i;
	export let show;
	export let showCollapse;
	export let title;
	export let doi;
	export let originalParagraph;
</script>

<style>
	.collapse__header {
	  padding: 1rem;
	  border: 1px solid grey;
	  transition: background 200ms ease-in-out;
	}
	.collapse__header:hover {
	  background: #f7f7f7;
	}
	.collapse__body {
	  padding: 1rem;
	  background: #f0f0f0;
	}
</style>

<div class="mb-3 bg-white drop-shadow-lg">
	<div class="flex items-center gap-3 pb-2 p-2">
		<div>
			<p class="text-xs">{i+1}. {title}</p>
			{#await getCitation(formatDOI(doi))}
			<p class="text-xxs mt-2 text-gray-400 italic">Loading a citation...</p>
			{:then res}
			<p class="text-xxxs mt-2 text-gray-400 italic">{res}</p>
			<a class="text-xxxs mt-1 inline-block text-blue-600 underline" href={getDOIUrl(formatDOI(doi))} target="_blank" rel="noreferrer">Open source paper</a>
			{/await}
		</div>
		<button class="rounded-sm bg-gray-200 px-1 py-0.5 text-xxs" on:click={showCollapse(i)}>{show === i ? 'Hide source' : 'View source'}</button>
	</div>
	{#if show === i}
	<div class="bg-gray-100 px-2 py-3" transition:slide>
		<p class="text-xxs text-gray-700 mb-2 font-semibold">Original paper text</p>
		<p class="text-xxs text-gray-700 italic">“(...) {originalParagraph} (...)”</p>
	</div>
	{/if}
</div>
