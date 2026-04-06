export function constructHTML(htmls, indice) {
    return `
    ${indice.map(i => htmls[i]).join("")}
    `
}

export function formatDOI(input) {
    let parts = input.split('_');

    if (parts.length < 3) {
        throw new Error("Input DOI format is invalid.");
    }
    const firstPart = parts.shift();
    const secondPart = parts.shift();
    const thirdPart = parts.shift();
    const remainingParts = parts.join('.');

    return `${firstPart}.${secondPart}/${thirdPart}${remainingParts ? '.' + remainingParts : ''}`;
}

export async function getCitation(doi) {
    const url = `https://doi.org/${doi}`;
    
    try {
        const response = await fetch(url, {
            headers: {
                Accept: 'text/x-bibliography; style=mla'
            }
        });

        if (response.ok) {
            let citation = await response.text();
            citation = citation.replace(/,? May \d{4}/, '')  // Remove ", May 2024"
                            .replace(/,? pp\. \d+–\d+\./, '')  // Remove ", pp. 1–19."
                            .replace(/Crossref/, '')  // Remove "Crossref"
                            .replace(/,? https:\/\/doi\.org\/[^\s]+/, '')  // Remove DOI URL
                            .trim();  // Trim any leading/trailing spaces
            return `${citation}.`;
        } else {
            console.error('Error fetching citation:', response.status, response.statusText);
        }
    } catch (error) {
        console.error('Fetch error:', error);
    }
}

export function getDOIUrl(doi) {
    return `https://doi.org/${doi}`;
}
