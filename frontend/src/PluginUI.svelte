<script>
	import { GlobalCSS } from 'figma-plugin-ds-svelte';
	import Spinner from 'svelte-spinner';
	import { onMount } from 'svelte';
	import Toggle from "svelte-toggle";
	import { Button, Input, Label, SelectMenu } from 'figma-plugin-ds-svelte';
	import { constructHTML, formatDOI, getCitation } from './utils.js';
	import { analyzeScreen, convertHTML, getPaperRecommendation, generateActionableGuidances, modifyDesign } from './genai.js';
	import Accordion from "./Accordion.svelte";

	let show = null;
	const items = ["One", "Two", "Three", "Four", "Five", "Six"];

	const showCollapse = i => {
		i === show ? (show = null) : (show = i);
	};

	let isLoading = false;
	
	let currentPage = 0;
	let previousPage = 0;
	let top_clusters = 8;

	
	let who = "";
	let domain = "";
	let modality = "";
	let pain_point = "";
	let client = "";
	let metric = "";
	
	let isToggled = true;
	
	let screens = {
		"html": [""],
		"screen_number": 1
	}

	let savedActionItems = []
	let htmlRequest = null;

	function getGuidanceLength(clusterIndex = selectedCluster) {
		if (!paperRecommendation[clusterIndex] || !paperRecommendation[clusterIndex].guidances) {
			return 0;
		}

		return paperRecommendation[clusterIndex].guidances.length;
	}

	function getWrappedGuidanceIndex(index, clusterIndex = selectedCluster) {
		const length = getGuidanceLength(clusterIndex);
		return length === 0 ? 0 : ((index % length) + length) % length;
	}

	function getSelectedGuidance(clusterIndex = selectedCluster, index = guidanceIndex) {
		const wrappedIndex = getWrappedGuidanceIndex(index, clusterIndex);
		if (!paperRecommendation[clusterIndex] || !paperRecommendation[clusterIndex].guidances) {
			return null;
		}

		return paperRecommendation[clusterIndex].guidances[wrappedIndex];
	}

	function saveActionItem(cluster_index, guidance_index) {
		const selectedGuidance = getSelectedGuidance(cluster_index, guidance_index);
		if (!selectedGuidance) {
			return;
		}

		savedActionItems.push(
			{
				"change_to_make": selectedGuidance["change_to_make"],
				"original_implication": paperRecommendation[selectedCluster]["translated_design_implication_action"],
				"toggle": true,
				"cluster_index": cluster_index,
				"guidance_index": guidance_index,
				"screen_after": selectedGuidance["screen_after"],
				"screen_before": constructHTML(
					screens["html"],
					selectedGuidance["applicable_screens"].map(a => a - 1)
				)
			}
		)
		savedActionItems = savedActionItems;
	}
	function removeActionItem(cluster_index, guidance_index) {
		savedActionItems = savedActionItems.filter(item => 
			!(item.cluster_index === cluster_index && item.guidance_index === guidance_index)
		);
	}

	$: currentScreen = (() => {
		try {
			const selectedGuidance = getSelectedGuidance();
			if (!selectedGuidance) {
				return "";
			}

			console.log(selectedGuidance["screen_after"])
			return isToggled
				? selectedGuidance["screen_after"]
				: constructHTML(
					screens["html"],
					selectedGuidance["applicable_screens"].map(a => a - 1)
				);
		} catch (error) {
			return "";
		}
	})();

	let guidanceIndex = 0;

	let paperRecommendation = []

	let selectedCluster = 0;
	
	let displayCount = 3;

	let tempImg;
	let img;

	$: currentGuidanceIndex = getWrappedGuidanceIndex(guidanceIndex);
	$: currentGuidance = getSelectedGuidance();
	
	function buildGuidanceSourceHTML(guidance) {
		return constructHTML(
			screens["html"],
			guidance["applicable_screens"].map(a => a - 1)
		);
	}

	function beginHTMLReconstruction(image) {
		htmlRequest = convertHTML(image)
			.then(response => {
				if (response) {
					screens = response;
				}

				return response;
			})
			.catch(error => {
				console.error("Error reconstructing HTML:", error);
				return null;
			});

		return htmlRequest;
	}

	function primeModifiedDesign(clusterIndex, guidanceIndex) {
		const cluster = paperRecommendation[clusterIndex];
		const guidance = cluster && cluster["guidances"] ? cluster["guidances"][guidanceIndex] : null;
		if (!guidance || guidance["has_begun"] || !guidance["is_visible"]) {
			return Promise.resolve(guidance ? guidance["screen_after"] : "");
		}

		guidance["has_begun"] = true;

		return modifyDesign(
			guidance["change_to_make"],
			buildGuidanceSourceHTML(guidance)
		)
			.then(response => {
				guidance["screen_after"] = response || "";
				return guidance["screen_after"];
			})
			.catch(error => {
				console.error("Error generating modified design:", error);
				guidance["has_begun"] = false;
				return "";
			});
	}

	function warmGuidancePreviews(clusterIndex) {
		const cluster = paperRecommendation[clusterIndex];
		const guidances = cluster && cluster["guidances"] ? cluster["guidances"] : [];
		const previewTasks = guidances
			.map((guidance, index) => guidance["is_visible"] ? primeModifiedDesign(clusterIndex, index) : null)
			.filter(Boolean);

		return Promise.allSettled(previewTasks);
	}

	async function getResponse(image) {
		isLoading = true;
		screens = {
			"html": [""],
			"screen_number": 1
		};
		paperRecommendation = [];
		selectedCluster = 0;
		guidanceIndex = 0;
		savedActionItems = [];

		beginHTMLReconstruction(image);
		const response = await analyzeScreen(image);

		if (!response) {
			isLoading = false;
			return;
		}

		who = response["who"] === "" ? "Not detected in the current design" : response["who"];  
		domain = response["domain"] === "" ? "Not detected in the current design" : response["domain"];  
		modality = response["modality"] === "" ? "Not detected in the current design" : response["modality"];  
		pain_point = response["pain_point"] === "" ? "Not detected in the current design" : response["pain_point"];  
		client = response["client"] === "" ? "Not detected in the current design" : response["client"];  
		metric = response["metric"] === "" ? "Not detected in the current design" : response["metric"];  

		isLoading = false;
		currentPage = 1;
	}


	async function getPapers(keywords, cluster_num) {
		isLoading = true;
		const response = await getPaperRecommendation(keywords, cluster_num);
		if (!response) {
			isLoading = false;
			return;
		}

		paperRecommendation = response;

		for (let item of paperRecommendation) {
			item["guidances_have_begun"] = false
			item["guidances_ready"] = false
		}

		console.log(paperRecommendation)

		isLoading = false

		currentPage = 2;
	}

	async function getActionableRecommendations(cluster_index) {
		if (!paperRecommendation[cluster_index]["guidances_have_begun"]) {
			paperRecommendation[cluster_index]["guidances_have_begun"] = true;

			const response = await generateActionableGuidances(img, paperRecommendation[cluster_index]["translated_design_implication_action"], paperRecommendation[cluster_index]["implications"].map(x => { return x["implication"]}));
			if (!response) {
				paperRecommendation[cluster_index]["guidances_have_begun"] = false;
				return;
			}

			console.log(response);
			paperRecommendation[cluster_index]["guidances"] = response;

			for (let item of paperRecommendation[cluster_index]["guidances"]) {
				item["has_begun"] = false;
				item["screen_after"] = "";
				item["bookmarked"] = false;
			}

			paperRecommendation[cluster_index]["guidances_ready"] = true;

			primeModifiedDesign(cluster_index, getWrappedGuidanceIndex(guidanceIndex, cluster_index));
			warmGuidancePreviews(cluster_index);
		}
	}

	function getModifiedDesign(guidance_index) {
		primeModifiedDesign(selectedCluster, guidance_index);
	}
	onMount(() => {
	})
	function setTooltips() {
		setTimeout(() => { tippy(document.querySelectorAll('.tooltip')) }, 1000);
	}

	onmessage = (event) => {
		if (event.data.pluginMessage.length == 0) {
			tempImg = ""
		}
		else {
			tempImg = `data:image/png;base64,${event.data.pluginMessage[0]}`
		}
	}
</script>

<div class="bg-white min-h-full h-max p-4 overflow-y">
	{#if isLoading}
	<div class="my-2 w-full text-center flex flex-col items-center">
		<Spinner
		size="50"
		speed="1000"
		color="#000000"
		thickness="2"
		gap="40"
		/>
		<p class="text-xs pt-1">Loading..</p>
	</div>
	{:else}
	{#if currentPage == 0}
	{#if tempImg == "" || !tempImg}
	<p class="text-sm font-light pt-3 pb-2 text-gray-700">First, select the design on the canvas that you're working on</p>
	{:else}
	<div class="flex column justify-content-center align-items-center">
		<img src="{tempImg}" alt="Selected design preview" style="max-width: 75%; max-height: 300px;"/>
		{#if !isLoading}
		<div class="flex p-xxsmall mt-xxsmall mb-xsmall justify-content-center">
			<button class="bg-white text-xs font-normal mt-4 py-2 px-3 border border-gray-300 rounded shadow text-gray-800 hover:bg-gray-100" on:click={() => {
				img = tempImg;
				getResponse(tempImg);
			}}>Analyze this design!</button>
		</div>
		{/if}
	</div>
	{/if}

	{:else if currentPage == 1}
	<div class="mb-4">
		<button class="text-sm text-gray-700 font-medium hover:font-bold" on:click={() => {currentPage -= 1;}}>← Back</button>
	</div>
	<p class="text-sm font-light pt-3 pb-2 text-gray-700 mb-3 leading-5">These are some design-related information elicited from your design.<br>Check and move on to the next step.</p>

	<p class="text-sm font-light pt-3 pb-2 text-gray-700"><span class="font-normal">Who</span> are you designing for?</p>
	<input bind:value={who} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="ex) description of the target user, demographics, or persona"/>
	<p class="text-sm font-light pt-5 pb-2 text-gray-700"><span class="font-normal">What</span> are you designing for?</p>
	<div class="flex flex-col gap-2">
		<div class="flex flex-row items-center">
			<p class="text-xs w-24">Domain</p>
			<input bind:value={domain} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="the field the design is intended for"/>
		</div>
		<div class="flex flex-row items-center">
			<p class="text-xs w-24">Modality</p>
			<input bind:value={modality} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="the primary mode of interaction or medium used in the design"/>
		</div>
		<div class="flex flex-row items-center">
			<p class="text-xs w-24">Pain point</p>
			<input bind:value={pain_point} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="the main challenge the design addresses for the user"/>
		</div>
		<div class="flex flex-row items-center">
			<p class="text-xs w-24">Client</p>
			<input bind:value={client} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="the entity benefiting from the users interacting with the design"/>
		</div>
		<div class="flex flex-row items-center">
			<p class="text-xs w-24">Metric</p>
			<input bind:value={metric} class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="the key performance indicator to measure the design's success"/>
		</div>
	</div>
	
	<div class="flex p-xxsmall mt-xxsmall mb-xsmall justify-content-center">
		<button class="bg-white text-xs font-normal mt-4 py-2 px-3 border border-gray-300 rounded shadow {(who && who != '') ? 'text-gray-800 hover:bg-gray-100':'text-gray-300 cursor-default'}" on:click={() => {
			if (who && who != '') {
				const temp_array = [who, domain, modality, pain_point, client, metric];
				const updated_array = temp_array.map(item => item === "Not detected in the current design" ? "" : item);

				console.log(updated_array)
				
				getPapers(updated_array, top_clusters);
			}
		}}>Next</button>
	</div>
	{:else if currentPage == 2}
	<div class="mb-4 flex items-center">
		<button class="text-sm text-gray-700 font-medium hover:font-bold" on:click={() => {currentPage -= 1;}}>← Back</button>
		<div class="grow"></div>
		<div class="flex items-center gap-3">
			<button class="text-sm text-gray-700 font-medium hover:font-bold" on:click={() => {currentPage += 100;}}>Saved items</button>
			<button class="text-sm text-gray-700 font-medium hover:font-bold" title="Settings" on:click={() => {previousPage = currentPage; currentPage = 200;}}><i class="fa-solid fa-gear"></i></button>
		</div>
	</div>
	<div>
		<p class="text-xs font-light pt-3 pb-2 text-gray-700 mb-3 leading-4">Here are the clusters of academic insights that may inspire your design.<br>Select the cluster you would like to explore.</p>
		{#each paperRecommendation.slice(0, displayCount) as item, index}
		<button class="text-left w-full" on:click={() => { if (screens["html"][0] != "") { getActionableRecommendations(index); selectedCluster = index; currentPage += 1; setTooltips(); guidanceIndex = 0;}}}>
			<div class="shadow-lg mb-3 flex hover:bg-gray-100 w-full">
				<div class="bg-blue-500"><div class="w-2 bg-blue-500"></div></div>
				<div class="p-2 flex-1">
					<p class="font-medium text-xs mb-1">{item["translated_design_implication_action"]}</p>
					<p class="font-light text-gray-500 text-xs italic">{item["implications"].length} insights from {[...new Set(item["implications"].map(item => { return item["paper_id"]}))].length} papers</p>
				</div>
				<div class="px-1 text-gray-500 flex items-center">&gt;</div>
			</div>
		</button>
		{/each}
		{#if displayCount < paperRecommendation.length}
		<div class="flex justify-content-center mt-4">
			<button class="flex gap-1 justify-content-center items-center" on:click={() => {isToggled = true; displayCount += 3}}>
				<svg xmlns="http://www.w3.org/2000/svg" width="20px" height="20px" style="vertical-align: middle; fill: #999999; overflow: hidden;" viewBox="0 0 1024 1024" version="1.1"><path d="M810.005333 554.005333l-256 0 0 256-84.010667 0 0-256-256 0 0-84.010667 256 0 0-256 84.010667 0 0 256 256 0 0 84.010667z"/></svg>
				<p class="font-normal text-xs text-gray-300 hover:text-gray-500">Load more</p>
			</button>
		</div>
		{/if}
	</div>
	{:else if currentPage == 3}
	<div class="mb-4 flex items-center">
		<button class="text-sm text-gray-700 font-medium hover:font-bold" on:click={() => {currentPage -= 1;}}>← Back</button>
		<div class="grow"></div>
		<div class="flex items-center gap-3">
			<button class="text-sm text-gray-700 font-medium hover:font-semibold" on:click={() => {currentPage += 100;}}>Saved items</button>
			<button class="text-sm text-gray-700 font-medium hover:font-semibold" title="Settings" on:click={() => {previousPage = currentPage; currentPage = 200;}}><i class="fa-solid fa-gear"></i></button>
		</div>
	</div>
	<div class="drop-shadow-lg bg-white mb-4">
		<div class="h-2 bg-blue-500"></div>
		<div class="p-3">
			<p class="text-sm leading-4 font-medium mb-4">{ paperRecommendation[selectedCluster]["translated_design_implication_action"] }</p>
			<p class="text-xs font-semibold mb-1"><i class="fa-solid fa-code-compare me-2"></i> Compare & contrast</p>
			<p class="text-xs mb-4">
				{paperRecommendation[selectedCluster]["context_comparison"]}
			</p>
			<p class="text-xs font-semibold mb-1"><i class="fa-solid fa-file-pen me-2"></i> Key insights</p>
			<p class="text-xs mb-4">
				{paperRecommendation[selectedCluster]["overarching_design_implication"]}
			</p>
			<p class="text-xs font-semibold mb-1"><i class="fa-solid fa-circle-question me-2"></i> What about my context?</p>
			<p class="text-xs">
				{paperRecommendation[selectedCluster]["translated_design_implication"]}
			</p>
		</div>
	</div>
	<p class="text-sm leading-4 font-medium mt-6 mb-4"><i class="fa-regular fa-lightbulb me-1"></i> Action items</p>
	<div class="drop-shadow-lg bg-white mb-4">
		{#if !paperRecommendation[selectedCluster]["guidances_ready"]}
		<div class="w-full py-2 text-center flex flex-col items-center">
			<Spinner size="50" speed="1000" color="#000000" thickness="2" gap="40"/>
			<p class="text-xs pt-1">Loading..</p>
		</div>
		{:else}
		<div class="p-3">
			<div class="flex items-center gap-2 mb-4">
				{#if currentGuidance && currentGuidance["is_visible"]}
				{#if currentGuidance["screen_after"] == ""}
				<Spinner size="30" speed="1000" color="#000000" thickness="2"/>
				{:else}
				<button on:click={() => {
					if (currentGuidance && currentGuidance["bookmarked"]) {
						removeActionItem(selectedCluster, currentGuidanceIndex);
					}
					else {
						saveActionItem(selectedCluster, currentGuidanceIndex);
					}
					currentGuidance["bookmarked"] = !currentGuidance["bookmarked"];
				}}>
					{#if currentGuidance && currentGuidance["bookmarked"]}
					<svg fill="#666" width="24px" height="24px" shape-rendering="geometricPrecision" text-rendering="geometricPrecision" image-rendering="optimizeQuality" fill-rule="evenodd" clip-rule="evenodd" viewBox="0 0 363 511.49">
						<path d="M46.73 0h256.78c16.33 0 31.2 6.71 41.98 17.48C356.29 28.29 363 43.17 363 59.5v443.54c0 4.66-3.79 8.45-8.45 8.45a8.41 8.41 0 01-5.42-1.96L181.42 378.99 13.64 509.68c-3.66 2.85-8.97 2.21-11.82-1.46a8.365 8.365 0 01-1.78-5.18L0 46.73c0-12.82 5.25-24.5 13.72-32.98C22.25 5.24 33.92 0 46.73 0zm80.74 190.23c-4.72-4.8-4.65-12.52.14-17.24 4.8-4.71 12.52-4.65 17.24.15l20.1 20.5 52.57-63.33c4.28-5.16 11.96-5.86 17.12-1.58 5.17 4.29 5.87 11.97 1.58 17.13l-61.98 74.62c-4.8 4.72-12.52 4.65-17.24-.14l-29.53-30.11zM181.5 62.04c31.14 0 59.38 12.64 79.82 33.09 20.44 20.41 33.09 48.64 33.09 79.81s-12.65 59.41-33.07 79.84c-20.43 20.43-48.67 33.07-79.84 33.07-31.18 0-59.4-12.64-79.83-33.07-20.43-20.46-33.08-48.7-33.08-79.84 0-31.13 12.64-59.35 33.08-79.8 20.47-20.47 48.69-33.1 79.83-33.1z"/>
					</svg>
					{:else}
					<svg fill="#666" width="24px" height="24px" shape-rendering="geometricPrecision" text-rendering="geometricPrecision" image-rendering="optimizeQuality" fill-rule="evenodd" clip-rule="evenodd" viewBox="0 0 363 511.49">
						<path fill-rule="nonzero" d="M46.73 0H303.5c16.34 0 31.21 6.71 41.99 17.48C356.29 28.29 363 43.17 363 59.5v443.53c0 4.67-3.79 8.46-8.46 8.46-2.05 0-3.95-.74-5.41-1.97L181.42 378.99 13.64 509.67c-3.66 2.86-8.97 2.21-11.82-1.45a8.413 8.413 0 01-1.78-5.19L0 46.73c0-12.82 5.25-24.5 13.72-32.98C22.25 5.24 33.92 0 46.73 0zm126.31 129.15c0-4.67 3.79-8.46 8.46-8.46 4.66 0 8.45 3.79 8.45 8.46v37.34h37.34c4.66 0 8.45 3.79 8.45 8.45 0 4.67-3.79 8.46-8.45 8.46h-37.34v37.33c0 4.67-3.79 8.46-8.45 8.46-4.67 0-8.46-3.79-8.46-8.46V183.4h-37.33c-4.66 0-8.45-3.79-8.45-8.46 0-4.66 3.79-8.45 8.45-8.45h37.33v-37.34zm8.46-67.13c31.17 0 59.41 12.64 79.84 33.07 20.43 20.43 33.08 48.68 33.08 79.85 0 31.14-12.64 59.37-33.08 79.81-20.47 20.47-48.7 33.12-79.84 33.12-31.18 0-59.42-12.66-79.85-33.08-20.43-20.44-33.07-48.67-33.07-79.85 0-31.15 12.65-59.39 33.07-79.82 20.46-20.45 48.7-33.1 79.85-33.1zm67.89 45.03c-17.36-17.37-41.38-28.12-67.89-28.12-26.53 0-50.54 10.75-67.91 28.1-17.36 17.37-28.1 41.39-28.1 67.91 0 26.51 10.75 50.53 28.11 67.89 17.37 17.37 41.39 28.13 67.9 28.13 26.53 0 50.55-10.75 67.89-28.1 17.38-17.37 28.12-41.38 28.12-67.92 0-26.51-10.75-50.52-28.12-67.89zm54.11-90.14H46.73c-8.21 0-15.68 3.35-21.06 8.73-5.41 5.42-8.76 12.88-8.76 21.09v439.04l158.84-123.72c2.98-2.71 7.58-2.98 10.87-.42l159.47 124.12V59.5c0-11.7-4.8-22.36-12.51-30.09-7.73-7.71-18.37-12.5-30.08-12.5z"/>
					</svg>
					{/if}
				</button>
				{/if}
				{/if}
				<p class="text-xs text-gray-700 flex-1">{currentGuidanceIndex+1}. {currentGuidance ? currentGuidance["change_to_make"] : ""}</p>
				<div class="text-center">
					<p class="text-xs leading-4 mb-1">{isToggled ? "After" : "Before"}</p>
					<Toggle toggled={isToggled} hideLabel={true} on:toggle={(e) => (isToggled = e.detail)} />
				</div>
			</div>
			{#if currentGuidance && (currentGuidance["screen_after"] == "") && (currentGuidance["is_visible"])}
			<div class="w-full text-center flex flex-col items-center">
				<Spinner size="50" speed="1000" color="#000000" thickness="2" gap="40"/>
				<p class="text-xs pt-1">Loading..</p>
			</div>
			{:else}
			<div class="flex w-full items-center gap-3">
				<div class="min-w-5">
					<button class="text-lg font-medium" on:click={() => {guidanceIndex -= 1; getModifiedDesign(getWrappedGuidanceIndex(guidanceIndex))}}>{"<"}</button>
				</div>
				<div class="flex flex-col flex-1 items-center justify-center">
					{#if currentGuidance && currentGuidance["is_visible"]}
					<div class="screen-container" bind:innerHTML={currentScreen} contenteditable="false"/>
					<p class="text-xxs text-gray-700 italic text-center mt-2">The preview is for inspirational purpose, and may not fully reflect the original design</p>
					{:else}
					<p class="text-xs">The preview is not available for this action item</p>
					{/if}
				</div>
				<div class="min-w-5">
					<button class="text-lg font-medium" on:click={() => {guidanceIndex += 1; getModifiedDesign(getWrappedGuidanceIndex(guidanceIndex))}}>{">"}</button>
				</div>
			</div>
			{/if}
		</div>
		{/if}
	</div>
	<div class="flex mt-8 items-center">
		<p class="text-sm leading-4 font-medium flex-1"><i class="fa-solid fa-book me-1"></i> Source</p>
		<p class="font-light text-gray-500 text-xxs italic">{paperRecommendation[selectedCluster]["implications"].length} insights from {[...new Set(paperRecommendation[selectedCluster]["implications"].map(item => { return item["paper_id"]}))].length} papers</p>
	</div>
	<div class="mt-4">
		{#each paperRecommendation[selectedCluster]["implications"] as implication, index}
		<Accordion i={index} show={show} showCollapse={showCollapse} title={implication.implication} doi={implication.paper_id} originalParagraph={implication.original_paragraph}/>
		{/each}
	</div>
	{:else if currentPage > 100 && currentPage < 200}
	<div class="mb-4 flex items-center">
		<button class="text-sm text-gray-700 font-medium hover:font-semibold" on:click={() => {currentPage -= 100;}}>← Back</button>
		<p class="text-sm grow text-center font-medium me-8 pe-6">Saved action items</p>
		<div class="flex-none"></div>
	</div>
	<div class="mt-4">
		{#if savedActionItems.length != 0}
		{#each savedActionItems as item}
		<div class="bg-white drop-shadow-lg mb-3">
			<div class="px-4 py-3">
				<div class="flex items-center gap-2 mb-4">
					<p class="text-xs leading-4 font-medium flex-1"><i class="fa-regular fa-lightbulb me-1"></i> Action item: <span class="font-light">{item["change_to_make"]}</span></p>
					<div class="text-center">
						<p class="text-xs leading-4 mb-1">{item["toggle"] ? "After" : "Before"}</p>
						<Toggle toggled={item["toggle"]} hideLabel={true} on:toggle={(e) => (item["toggle"] = e.detail)} />
					</div>
				</div>
				<div>
					<div class="flex w-full items-center gap-3">
						<div class="flex flex-col flex-1 items-center justify-center mb-4">
							{#if item["toggle"]}
							<div class="screen-container" bind:innerHTML={item["screen_after"]} contenteditable="false"/>
							{:else}
							<div class="screen-container" bind:innerHTML={item["screen_before"]} contenteditable="false"/>
							{/if}
						</div>
					</div>
				</div>
			</div>
			<div class="bg-gray-100 px-4 py-2">
				<p class="text-xxs text-gray-700 font-normal">Original design insight: {item["original_implication"]}</p>
			</div>
		</div>
		{/each}
		{:else}
		<p class="text-sm text-gray-500 text-center pt-4">No saved action item</p>
		{/if}
	</div>
	{:else if currentPage == 200}
	<div class="mb-4 flex items-center">
		<button class="text-sm text-gray-700 font-medium hover:font-semibold" on:click={() => {currentPage = previousPage;}}>← Back</button>
		<p class="text-sm grow text-center font-medium me-8 pe-6">Settings</p>
		<div class="flex-none"></div>
	</div>
	<div class="mt-4">
		<p class="text-sm font-light pt-3 pb-2 text-gray-700 mb-3 leading-5">Configure the parameters for design analysis.</p>
		<div class="flex flex-col gap-2">
			<div class="flex flex-row items-center">
				<p class="text-xs w-32 font-medium">Number of clusters</p>
				<input type="number" bind:value={top_clusters} min="2" max="10" class="text-xs bg-gray-200 appearance-none border-2 border-gray-200 rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:bg-white focus:border-purple-500" placeholder="e.g., 8"/>
			</div>
		</div>
		<p class="text-xs text-gray-500 mt-4 italic">Note: Changes to the number of clusters will take effect the next time you analyze a design. ReFinE caps clusters at 10.</p>
	</div>
	{/if}
	{/if}
</div>

<style>
	:global(p) {
		font-family: "Inter" !important;
	}
	:global(.text-xxs) {
		font-size: 0.625rem !important;
		line-height: .75rem !important;
	}
	:global(.text-xxxs) {
		font-size: 0.55rem !important;
		line-height: .625rem !important;
	}
	:global(body) { 
		padding: 0 !important
	}
	.screen-container {
		display: flex;
		flex: 1 !important;
		flex-wrap: wrap;
		gap: 10px;
		overflow: hidden;
		min-width: 100%; 
		justify-content: center;
	}
	:global(.screen-container > div) {
		zoom: 0.75
	}
</style>
