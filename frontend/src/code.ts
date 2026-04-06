figma.showUI(__html__, { width: 400, height: 1000, themeColors: true });

figma.on("selectionchange", () => {
    if (figma.currentPage.selection.length > 0) {
        //JSON_REST_V1
        figma.currentPage.selection[0].exportAsync({
            format: 'PNG',
            constraint: { type: 'SCALE', value: 1 },
        }).then(bytes => {
            figma.ui.postMessage([figma.base64Encode(bytes)]);
        });
    }
    else {
        figma.ui.postMessage("");
    }
});
figma.ui.onmessage = msg => {
};
