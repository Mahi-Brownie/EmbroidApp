let selectedFile = null;
let previewObjectUrl = null;
let storedDownloadUrl = null;
let storedDownloadFilename = null;

const DEFAULT_BUTTON_TEXT = "Convert to embroidery";
const UPLOADING_TEXT = "Uploading…";
const CONVERTING_TEXT = "Converting…";

const ERROR_NO_FILE_SELECTED = "Please choose an image first.";
const ERROR_UNSUPPORTED_TYPE =
    "That file type isn't supported. Please upload a JPG, PNG, or SVG.";
const ERROR_FILE_TOO_LARGE =
    "That image is too large. Please use an image under 20 MB.";
const ERROR_BACKGROUND =
    "We couldn't clean up the background of your image. Try a photo with a clear, solid background.";
const ERROR_QUANTIZATION =
    "We couldn't simplify the colours in your image. Try an image with fewer, bolder colours.";
const ERROR_VECTORIZATION =
    "We couldn't convert your image to a vector format. Try a simpler image with clear shapes and bold colours.";
const ERROR_DIGITIZING =
    "We couldn't create the embroidery file from your design. Please try again in a moment.";
const ERROR_NETWORK =
    "We couldn't reach the server. Please check your internet connection and try again.";
const ERROR_EXPIRED =
    "That file has expired. Please convert your image again.";

const fileInput = document.getElementById("file-input");
const chooseBtn = document.getElementById("choose-btn");
const convertBtn = document.getElementById("convert-btn");
const spinner = document.getElementById("spinner");
const errorMsg = document.getElementById("error-msg");
const previewContainer = document.getElementById("preview-container");
const previewImg = document.getElementById("preview-img");
const successMsg = document.getElementById("success-msg");
const downloadAgainBtn = document.getElementById("download-again-btn");
const machineInstructions = document.getElementById("machine-instructions");

function triggerDownload(url, filename) {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
}

function setIdleState() {
    convertBtn.disabled = false;
    convertBtn.textContent = DEFAULT_BUTTON_TEXT;
    spinner.hidden = true;
}

function setUploadingState() {
    convertBtn.disabled = true;
    convertBtn.textContent = UPLOADING_TEXT;
    spinner.hidden = false;
}

function setProcessingState() {
    convertBtn.disabled = true;
    convertBtn.textContent = CONVERTING_TEXT;
    spinner.hidden = false;
}

function clearError() {
    errorMsg.hidden = true;
    errorMsg.textContent = "";
}

function showError(message) {
    errorMsg.textContent = message;
    errorMsg.hidden = false;
}

function hideSuccess() {
    successMsg.hidden = true;
    downloadAgainBtn.hidden = true;
    machineInstructions.hidden = true;
}

function showSuccess() {
    successMsg.hidden = false;
    downloadAgainBtn.hidden = false;
    machineInstructions.hidden = false;
}

function mapServerError(message) {
    const serverMessage = typeof message === "string" ? message : "";

    if (serverMessage.includes("file type isn't supported")) {
        return ERROR_UNSUPPORTED_TYPE;
    }
    if (serverMessage.includes("too large")) {
        return ERROR_FILE_TOO_LARGE;
    }
    if (serverMessage.includes("clean up the background")) {
        return ERROR_BACKGROUND;
    }
    if (serverMessage.includes("simplify the colours")) {
        return ERROR_QUANTIZATION;
    }
    if (serverMessage.includes("convert your image to a vector format")) {
        return ERROR_VECTORIZATION;
    }
    if (serverMessage.includes("create the embroidery file from your design")) {
        return ERROR_DIGITIZING;
    }

    return ERROR_DIGITIZING;
}

async function tryDownloadWithCheck(url, filename) {
    try {
        const headResponse = await fetch(url, { method: "HEAD" });
        if (headResponse.status !== 200) {
            showError(ERROR_EXPIRED);
            return false;
        }
    } catch {
        showError(ERROR_NETWORK);
        return false;
    }

    triggerDownload(url, filename);
    return true;
}

chooseBtn.addEventListener("click", () => {
    fileInput.click();
});

fileInput.addEventListener("change", () => {
    const file = fileInput.files[0];
    if (!file) {
        return;
    }

    selectedFile = file;
    if (previewObjectUrl) {
        URL.revokeObjectURL(previewObjectUrl);
    }
    previewObjectUrl = URL.createObjectURL(file);
    previewImg.src = previewObjectUrl;
    previewContainer.hidden = false;
    clearError();
    hideSuccess();
    setIdleState();
});

window.addEventListener("beforeunload", () => {
    if (previewObjectUrl) {
        URL.revokeObjectURL(previewObjectUrl);
    }
});

downloadAgainBtn.addEventListener("click", async () => {
    clearError();
    if (!storedDownloadUrl || !storedDownloadFilename) {
        showError(ERROR_EXPIRED);
        return;
    }

    await tryDownloadWithCheck(storedDownloadUrl, storedDownloadFilename);
});

convertBtn.addEventListener("click", async () => {
    clearError();
    hideSuccess();

    if (!selectedFile) {
        showError(ERROR_NO_FILE_SELECTED);
        setIdleState();
        return;
    }

    const formData = new FormData();
    formData.append("image", selectedFile);

    setUploadingState();

    try {
        const response = await fetch("/api/convert", {
            method: "POST",
            body: formData,
        });

        setProcessingState();

        let data = {};
        try {
            data = await response.json();
        } catch {
            data = {};
        }

        if (response.ok) {
            storedDownloadUrl = data.download_url;
            storedDownloadFilename = data.filename;
            clearError();
            showSuccess();
            await tryDownloadWithCheck(storedDownloadUrl, storedDownloadFilename);
            return;
        }

        showError(mapServerError(data.error));
    } catch {
        showError(ERROR_NETWORK);
    } finally {
        setIdleState();
    }
});

setIdleState();
