const baseURL = ""; // put baseurl here

function extractBase64Image(image) {
    return image.replace(/^data:image\/[a-zA-Z]+;base64,/, "");
}

async function postJson(path, payload, errorMessage) {
    try {
        const response = await fetch(`${baseURL}${path}`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify(payload),
        });

        if (!response.ok) {
            throw new Error(`HTTP error! Status: ${response.status}`);
        }

        const result = await response.json();
        return result.result;
    } catch (error) {
        console.error(errorMessage, error);
        return null;
    }
}

export function analyzeScreen(image) {
    return postJson(
        "/analyze_screen",
        { base64: extractBase64Image(image) },
        "Error uploading image:"
    );
}

export function convertHTML(image) {
    return postJson(
        "/convert_html",
        { base64: extractBase64Image(image) },
        "Error uploading image:"
    );
}

export function getPaperRecommendation(keywords, top_clusters = 8) {
    return postJson(
        "/recommend_papers",
        { strings: keywords, top_clusters },
        "Error fetching recommendations:"
    );
}

export function generateActionableGuidances(image, overall_design_goal, design_implications) {
    return postJson(
        "/generate_actionable_guidances",
        {
            image: extractBase64Image(image),
            overall_design_goal,
            design_implications,
        },
        "Error fetching recommendations:"
    );
}

export function modifyDesign(userRequest, originalHTML) {
    return postJson(
        "/modify_design",
        { user_request: userRequest, original_html: originalHTML },
        "Error fetching recommendations:"
    );
}
