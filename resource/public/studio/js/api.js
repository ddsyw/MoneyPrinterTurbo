/* Studio REST client — classic MPT + story pipeline + image settings */
const StudioAPI = (() => {
  const V1 = "/api/v1";

  async function request(path, options = {}) {
    const res = await fetch(V1 + path, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });
    let payload = null;
    try {
      payload = await res.json();
    } catch (_) {
      payload = null;
    }
    if (!res.ok) {
      const detail =
        (payload && (payload.detail || payload.message || payload.error)) ||
        res.statusText ||
        "request failed";
      throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    }
    if (payload && typeof payload.status === "number" && payload.status >= 400) {
      throw new Error(payload.message || "api error");
    }
    return payload && Object.prototype.hasOwnProperty.call(payload, "data")
      ? payload.data
      : payload;
  }

  return {
    // classic short video
    createVideo: (body) =>
      request("/videos", { method: "POST", body: JSON.stringify(body) }),
    getTask: (taskId) => request(`/tasks/${taskId}`),
    generateScript: (body) =>
      request("/scripts", { method: "POST", body: JSON.stringify(body) }),
    generateTerms: (body) =>
      request("/terms", { method: "POST", body: JSON.stringify(body) }),

    // story pipeline
    storyToImages: (body) =>
      request("/pipeline/story-to-images", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    imagesToVideo: (body) =>
      request("/pipeline/images-to-video", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    storyToVideo: (body) =>
      request("/pipeline/story-to-video", {
        method: "POST",
        body: JSON.stringify(body),
      }),

    // image settings
    getImageSettings: () => request("/images/settings"),
    updateImageSettings: (body) =>
      request("/images/settings", {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    listImageProviders: () => request("/images/providers"),
  };
})();
