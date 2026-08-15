/**
 * Toonflow AI供应商模板 - Grok (xAI)
 * @version 1.6
 *
 * 说明：
 * 1) 文本：createXai / createOpenAICompatible（grok-4.6 / 4.5 / 4.20 等）
 * 2) 图片：/v1/images/generations | /v1/images/edits
 * 3) 视频：/v1/videos/generations + 轮询 /v1/videos/{request_id}
 * 4) baseUrl 需以 /v1 结尾，例如 https://api.x.ai/v1
 * 模型列表对齐官方 xAI Python SDK 示例（https://github.com/xai-org/xai-sdk-python）
 */

// ============================================================
// 类型定义
// ============================================================

type VideoMode =
  | "singleImage"
  | "startEndRequired"
  | "endFrameOptional"
  | "startFrameOptional"
  | "text"
  | (`videoReference:${number}` | `imageReference:${number}` | `audioReference:${number}`)[];

interface TextModel {
  name: string;
  modelName: string;
  type: "text";
  think: boolean;
}

interface ImageModel {
  name: string;
  modelName: string;
  type: "image";
  mode: ("text" | "singleImage" | "multiReference")[];
  associationSkills?: string;
}

interface VideoModel {
  name: string;
  modelName: string;
  type: "video";
  mode: VideoMode[];
  associationSkills?: string;
  audio: "optional" | false | true;
  durationResolutionMap: { duration: number[]; resolution: string[] }[];
}

interface TTSModel {
  name: string;
  modelName: string;
  type: "tts";
  voices: { title: string; voice: string }[];
}

interface VendorConfig {
  id: string;
  version: string;
  name: string;
  author: string;
  description?: string;
  icon?: string;
  inputs: { key: string; label: string; type: "text" | "password" | "url"; required: boolean; placeholder?: string; disabled?: boolean }[];
  inputValues: Record<string, string>;
  models: (TextModel | ImageModel | VideoModel | TTSModel)[];
}

type ReferenceList =
  | { type: "image"; sourceType: "base64"; base64: string }
  | { type: "audio"; sourceType: "base64"; base64: string }
  | { type: "video"; sourceType: "base64"; base64: string };

interface ImageConfig {
  prompt: string;
  referenceList?: Extract<ReferenceList, { type: "image" }>[];
  size: "1K" | "2K" | "4K";
  aspectRatio: `${number}:${number}`;
}

interface VideoConfig {
  duration: number;
  resolution: string;
  aspectRatio: "16:9" | "9:16";
  prompt: string;
  referenceList?: ReferenceList[];
  audio?: boolean;
  mode: VideoMode[];
}

interface TTSConfig {
  text: string;
  voice: string;
  speechRate: number;
  pitchRate: number;
  volume: number;
  referenceList?: Extract<ReferenceList, { type: "audio" }>[];
}

interface PollResult {
  completed: boolean;
  data?: string;
  error?: string;
}

// ============================================================
// 全局声明
// ============================================================

declare const axios: any;
declare const logger: (msg: string) => void;
declare const jsonwebtoken: any;
declare const zipImage: (base64: string, size: number) => Promise<string>;
declare const zipImageResolution: (base64: string, w: number, h: number) => Promise<string>;
declare const mergeImages: (base64Arr: string[], maxSize?: string) => Promise<string>;
declare const urlToBase64: (url: string, headers?: Record<string, string>) => Promise<string>;
declare const pollTask: (fn: () => Promise<PollResult>, interval?: number, timeout?: number) => Promise<PollResult>;
declare const createOpenAI: any;
declare const createDeepSeek: any;
declare const createZhipu: any;
declare const createQwen: any;
declare const createAnthropic: any;
declare const createOpenAICompatible: any;
declare const createXai: any;
declare const createMinimax: any;
declare const createGoogleGenerativeAI: any;
declare const FormData: any;
declare const exports: {
  vendor: VendorConfig;
  textRequest: (m: TextModel, t: boolean, tl: 0 | 1 | 2 | 3) => any;
  imageRequest: (c: ImageConfig, m: ImageModel) => Promise<string>;
  videoRequest: (c: VideoConfig, m: VideoModel) => Promise<string>;
  ttsRequest: (c: TTSConfig, m: TTSModel) => Promise<string>;
  checkForUpdates?: () => Promise<{ hasUpdate: boolean; latestVersion: string; notice: string }>;
  updateVendor?: () => Promise<string>;
};

// ============================================================
// 供应商配置
// ============================================================

// Official xAI SDK currently documents 480p/720p for base video;
// 1080p + multi-reference is mainly for Imagine Video 1.5 family.
const VIDEO_DURATION_MAP_BASE = [
  {
    duration: [5, 6, 8, 10, 12, 15],
    resolution: ["480p", "720p"],
  },
];
const VIDEO_DURATION_MAP_V15 = [
  {
    duration: [5, 6, 8, 10, 12, 15],
    resolution: ["480p", "720p", "1080p"],
  },
];

const vendor: VendorConfig = {
  id: "grok",
  version: "1.7",
  author: "MoneyPrinterTurbo",
  name: "Grok (xAI)",
  description:
    "xAI Grok 文本 / 出图 / 视频适配。支持官方 `https://api.x.ai/v1` 与 OpenAI 兼容中转。\\n\\n" +
    "- 文本：Grok 4.6 / 4.5 / 4.20 等新模型\\n" +
    "- 图片：Grok Imagine Image\\n" +
    "- 视频：Grok Imagine Video\\n\\n" +
    "[xAI 控制台](https://console.x.ai/) · [模型文档](https://docs.x.ai/docs/models) · [官方 SDK](https://github.com/xai-org/xai-sdk-python)",
  inputs: [
    { key: "apiKey", label: "API密钥", type: "password", required: true, placeholder: "xai-... 或中转 sk-..." },
    {
      key: "baseUrl",
      label: "请求地址",
      type: "url",
      required: true,
      placeholder: "以 /v1 结束，示例：https://api.x.ai/v1",
    },
  ],
  inputValues: {
    apiKey: "",
    baseUrl: "https://api.x.ai/v1",
  },
  models: [
    // ---- text (from official xAI Python SDK examples / docs) ----
    { name: "Grok 4.6", modelName: "grok-4.6", type: "text", think: true },
    { name: "Grok 4.5", modelName: "grok-4.5", type: "text", think: true },
    { name: "Grok 4.20", modelName: "grok-4.20", type: "text", think: true },
    { name: "Grok 4.20 Non-Reasoning", modelName: "grok-4.20-non-reasoning", type: "text", think: false },
    { name: "Grok 4.1", modelName: "grok-4.1", type: "text", think: false },
    { name: "Grok 4", modelName: "grok-4", type: "text", think: false },
    { name: "Grok 4 Latest", modelName: "grok-4-latest", type: "text", think: false },
    { name: "Grok 4 Fast Reasoning", modelName: "grok-4-fast-reasoning", type: "text", think: true },
    { name: "Grok 4 Fast Non-Reasoning", modelName: "grok-4-fast-non-reasoning", type: "text", think: false },
    { name: "Grok 3", modelName: "grok-3", type: "text", think: false },
    { name: "Grok 3 Mini", modelName: "grok-3-mini", type: "text", think: true },
    // ---- image ----
    {
      name: "Grok Imagine Image",
      modelName: "grok-imagine-image",
      type: "image",
      mode: ["text", "singleImage", "multiReference"],
    },
    {
      name: "Grok Imagine Image Pro",
      modelName: "grok-imagine-image-pro",
      type: "image",
      mode: ["text", "singleImage", "multiReference"],
    },
    {
      name: "Grok Imagine Quality",
      modelName: "grok-imagine-image-quality",
      type: "image",
      mode: ["text", "singleImage", "multiReference"],
    },
    // ---- video ----
    {
      name: "Grok Imagine Video",
      modelName: "grok-imagine-video",
      type: "video",
      // base model: text / single start frame only (multi-ref often 400 on gateways)
      mode: ["text", "singleImage", "startFrameOptional"],
      audio: true,
      durationResolutionMap: VIDEO_DURATION_MAP_BASE,
    },
    {
      name: "Grok Imagine Video 1.5",
      modelName: "grok-imagine-video-1.5",
      type: "video",
      mode: ["text", "singleImage", "startFrameOptional", ["imageReference:4"]],
      audio: true,
      durationResolutionMap: VIDEO_DURATION_MAP_V15,
    },
    {
      name: "Grok Imagine Video 1.5 Preview",
      modelName: "grok-imagine-video-1.5-preview",
      type: "video",
      mode: ["text", "singleImage", "startFrameOptional", ["imageReference:4"]],
      audio: true,
      durationResolutionMap: VIDEO_DURATION_MAP_V15,
    },
  ],
};

// ============================================================
// 工具
// ============================================================

const normalizeBaseUrl = (raw: string): string => {
  let base = (raw || "").trim().replace(/\/+$/, "");
  if (!base) throw new Error("缺少请求地址 baseUrl");
  if (!/\/v1$/i.test(base) && /api\.x\.ai$/i.test(base)) {
    base = `${base}/v1`;
  }
  return base;
};

const getApiKey = (): string => {
  if (!vendor.inputValues.apiKey) throw new Error("缺少 API Key");
  return vendor.inputValues.apiKey.replace(/^Bearer\s+/i, "").trim();
};

const getHeaders = () => ({
  "Content-Type": "application/json",
  Authorization: `Bearer ${getApiKey()}`,
});

const ensureDataUrl = (b64OrDataUrl: string, mime = "image/png"): string => {
  if (!b64OrDataUrl) return b64OrDataUrl;
  if (b64OrDataUrl.startsWith("data:")) return b64OrDataUrl;
  return `data:${mime};base64,${b64OrDataUrl}`;
};

const stripDataUrl = (s: string): string => {
  if (!s) return s;
  const i = s.indexOf("base64,");
  return i >= 0 ? s.slice(i + 7) : s;
};

const mapPixelSize = (size: ImageConfig["size"], aspectRatio: string): string => {
  const ar = (aspectRatio || "1:1").trim();
  const [awRaw, ahRaw] = ar.split(":");
  const aw = Number(awRaw) || 1;
  const ah = Number(ahRaw) || 1;
  const long = size === "4K" ? 2048 : size === "2K" ? 1536 : 1024;
  if (Math.abs(aw - ah) < 1e-6) return `${long}x${long}`;
  if (aw > ah) return size === "1K" ? "1792x1024" : "2048x1152";
  return size === "1K" ? "1024x1792" : "1152x2048";
};

const mapVideoResolution = (resolution: string): string => {
  const r = (resolution || "").toLowerCase().trim();
  if (["480p", "720p", "1080p"].includes(r)) return r;
  if (r === "1280x720" || r === "720") return "720p";
  if (r === "854x480" || r === "640x480" || r === "480") return "480p";
  if (r === "1920x1080" || r === "1080") return "1080p";
  // fallback by pixel string
  if (r.includes("1080")) return "1080p";
  if (r.includes("720")) return "720p";
  if (r.includes("480")) return "480p";
  return "720p";
};

const extractImageFromResponse = async (data: any): Promise<string> => {
  if (!data) throw new Error("空的图片响应");
  if (typeof data === "string") {
    if (data.startsWith("http")) return await urlToBase64(data);
    return ensureDataUrl(data);
  }
  const arr = Array.isArray(data.data) ? data.data : Array.isArray(data) ? data : null;
  if (arr && arr.length) {
    const item = arr[0] || {};
    const b64 = item.b64_json || item.image_base64 || item.base64;
    if (b64) return ensureDataUrl(b64);
    const u = item.url || item.image_url || item.imageUrl;
    if (u) return await urlToBase64(typeof u === "string" ? u : u.url || "");
  }
  const directB64 = data.b64_json || data.image_base64 || data.base64 || data.image;
  if (typeof directB64 === "string" && directB64.length > 64) return ensureDataUrl(directB64);
  const directUrl = data.url || data.image_url || data.imageUrl;
  if (typeof directUrl === "string" && directUrl.startsWith("http")) return await urlToBase64(directUrl);
  throw new Error(`无法解析图片响应: ${JSON.stringify(data).slice(0, 400)}`);
};

const postJson = async (baseURL: string, path: string, body: any) => {
  const url = `${baseURL}${path.startsWith("/") ? path : `/${path}`}`;
  const resp = await fetch(url, {
    method: "POST",
    headers: getHeaders(),
    body: JSON.stringify(body),
  });
  const text = await resp.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}: ${typeof data === "string" ? data : JSON.stringify(data).slice(0, 600)}`);
  }
  return data;
};

const getJson = async (baseURL: string, path: string) => {
  const url = `${baseURL}${path.startsWith("/") ? path : `/${path}`}`;
  const resp = await fetch(url, {
    method: "GET",
    headers: getHeaders(),
  });
  const text = await resp.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}: ${typeof data === "string" ? data : JSON.stringify(data).slice(0, 600)}`);
  }
  return data;
};

// ============================================================
// 适配器函数
// ============================================================

const textRequest = (model: TextModel, think: boolean, thinkLevel: 0 | 1 | 2 | 3) => {
  const apiKey = getApiKey();
  const baseURL = normalizeBaseUrl(vendor.inputValues.baseUrl);
  const isOfficialXai = /api\.x\.ai/i.test(baseURL);
  if (isOfficialXai) {
    return createXai({ apiKey, baseURL }).chat(model.modelName);
  }
  return createOpenAICompatible({
    name: "grok",
    apiKey,
    baseURL,
  }).chatModel(model.modelName);
};

const imageRequest = async (config: ImageConfig, model: ImageModel): Promise<string> => {
  getApiKey();
  const baseURL = normalizeBaseUrl(vendor.inputValues.baseUrl);
  const pixelSize = mapPixelSize(config.size || "1K", config.aspectRatio || "1:1");
  const refs = (config.referenceList || []).map((r) => r.base64).filter(Boolean);

  logger(`[Grok 图片] model=${model.modelName} size=${pixelSize} ar=${config.aspectRatio} refs=${refs.length}`);

  const genBodies: any[] = [
    {
      model: model.modelName,
      prompt: config.prompt,
      n: 1,
      response_format: "b64_json",
      aspect_ratio: config.aspectRatio || "1:1",
      ...(refs.length === 1
        ? { image: { url: ensureDataUrl(refs[0]), type: "image_url" } }
        : refs.length > 1
          ? { images: refs.map((u) => ({ url: ensureDataUrl(u), type: "image_url" })) }
          : {}),
    },
    {
      model: model.modelName,
      prompt: config.prompt,
      n: 1,
      size: pixelSize,
      response_format: "b64_json",
      ...(refs.length ? { reference_images: refs.map(ensureDataUrl) } : {}),
    },
    {
      model: model.modelName,
      prompt: config.prompt,
      n: 1,
      size: pixelSize,
      response_format: "b64_json",
    },
    {
      model: model.modelName,
      prompt: config.prompt,
      n: 1,
      response_format: "b64_json",
    },
    {
      model: model.modelName,
      prompt: config.prompt,
      n: 1,
    },
  ];

  let lastErr: any = null;
  for (const body of genBodies) {
    try {
      // edits path when refs present (xAI style)
      const path = refs.length > 0 && body.image ? "/images/edits" : "/images/generations";
      // if first body with image uses generations, also try edits
      const data = await postJson(baseURL, path, body);
      return await extractImageFromResponse(data);
    } catch (e: any) {
      lastErr = e;
      logger(`[Grok 图片] 失败: ${e?.message || e}`);
    }
  }

  if (refs.length > 0) {
    for (const body of [
      {
        model: model.modelName,
        prompt: config.prompt,
        image: { url: ensureDataUrl(refs[0]), type: "image_url" },
        n: 1,
        response_format: "b64_json",
        aspect_ratio: config.aspectRatio || "1:1",
      },
      {
        model: model.modelName,
        prompt: config.prompt,
        image: ensureDataUrl(refs[0]),
        n: 1,
        response_format: "b64_json",
      },
    ]) {
      try {
        const data = await postJson(baseURL, "/images/edits", body);
        return await extractImageFromResponse(data);
      } catch (e: any) {
        lastErr = e;
        logger(`[Grok 图片] edits 失败: ${e?.message || e}`);
      }
    }
  }

  throw new Error(`Grok 出图失败: ${lastErr?.message || lastErr || "unknown"}`);
};

const extractVideoUrl = (statusResp: any): string => {
  if (!statusResp) return "";
  const candidates = [
    statusResp?.video?.url,
    statusResp?.video?.video_url,
    statusResp?.video?.download_url,
    statusResp?.video?.content_url,
    statusResp?.video?.uri,
    statusResp?.data?.video?.url,
    statusResp?.data?.video_url,
    statusResp?.data?.url,
    statusResp?.url,
    statusResp?.result?.url,
    statusResp?.output?.url,
    statusResp?.content,
    statusResp?.video?.content,
    // some gateways return video as plain string path/url
    typeof statusResp?.video === "string" ? statusResp.video : "",
    typeof statusResp?.data === "string" ? statusResp.data : "",
  ];
  for (const c of candidates) {
    if (typeof c === "string" && c.trim()) return c.trim();
    if (c && typeof c === "object") {
      if (typeof c.url === "string" && c.url.trim()) return c.url.trim();
      if (typeof c.href === "string" && c.href.trim()) return c.href.trim();
    }
  }
  // fallback: if request_id known and done, xAI content endpoint
  const rid = statusResp?.request_id || statusResp?.id || statusResp?.data?.request_id;
  const st = String(statusResp?.status || statusResp?.data?.status || "").toLowerCase();
  if (rid && ["done", "completed", "succeeded", "success"].includes(st)) {
    return `/v1/videos/${rid}/content`;
  }
  return "";
};

const resolveMediaUrl = (raw: any, baseURL: string): string => {
  if (raw == null) return "";
  let s = "";
  if (typeof raw === "string") s = raw.trim();
  else if (typeof raw === "object") s = String(raw.url || raw.video_url || raw.download_url || raw.href || "").trim();
  else s = String(raw).trim();
  if (!s) return "";

  // already absolute
  if (/^https?:\/\//i.test(s)) return s;
  // protocol-relative
  if (s.startsWith("//")) return `https:${s}`;

  // xAI often returns relative: /v1/videos/{id}/content
  const base = (baseURL || "").replace(/\/+$/, "");
  // base is like https://api.x.ai/v1
  if (s.startsWith("/v1/")) {
    // if base ends with /v1, strip duplicate
    const origin = base.replace(/\/v1$/i, "");
    return `${origin}${s}`;
  }
  if (s.startsWith("/")) {
    // absolute path on same host
    try {
      const u = new URL(base.startsWith("http") ? base : `https://${base}`);
      return `${u.origin}${s}`;
    } catch {
      return `${base}${s}`;
    }
  }
  // relative path
  return `${base}/${s.replace(/^\/+/, "")}`;
};

const abToBase64 = (ab: ArrayBuffer): string => {
  // VM sandbox may not have Buffer; encode via bytes
  const bytes = new Uint8Array(ab);
  const chunk = 0x8000;
  let binary = "";
  for (let i = 0; i < bytes.length; i += chunk) {
    const sub = bytes.subarray(i, i + chunk);
    binary += String.fromCharCode.apply(null, Array.from(sub) as any);
  }
  // btoa may be missing in node vm — fallback to manual base64
  if (typeof btoa === "function") return btoa(binary);
  const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  let out = "";
  const len = bytes.length;
  for (let i = 0; i < len; i += 3) {
    const a = bytes[i];
    const b = i + 1 < len ? bytes[i + 1] : 0;
    const c = i + 2 < len ? bytes[i + 2] : 0;
    const triple = (a << 16) | (b << 8) | c;
    out += chars[(triple >> 18) & 63];
    out += chars[(triple >> 12) & 63];
    out += i + 1 < len ? chars[(triple >> 6) & 63] : "=";
    out += i + 2 < len ? chars[triple & 63] : "=";
  }
  return out;
};

const downloadToDataUrl = async (raw: any, apiKey: string, baseURL: string): Promise<string> => {
  if (raw == null) throw new Error("视频结果为空");
  if (typeof raw === "object") {
    raw = raw.url || raw.video_url || raw.download_url || "";
  }
  let s = "";
  if (typeof raw === "string") s = raw.trim();
  else if (typeof raw === "object") s = String(raw.url || raw.video_url || raw.download_url || "").trim();
  else s = String(raw).trim();
  if (!s) throw new Error("视频结果为空字符串");

  if (s.startsWith("data:")) {
    const b64 = s.split(",").pop() || "";
    if (b64.length < 8000) throw new Error("视频 data URL 过短，不是有效成片");
    return s;
  }

  if (!/^https?:\/\//i.test(s) && !s.includes("://") && !s.startsWith("/") && s.replace(/\s+/g, "").length > 256) {
    return `data:video/mp4;base64,${s.replace(/\s+/g, "")}`;
  }

  // xAI/网关官方: done 后 video.url 常为 /v1/videos/{id}/content，必须 Bearer 下载
  s = resolveMediaUrl(s, baseURL);
  logger(`[Grok 视频] 解析媒体地址: ${s.slice(0, 200)}`);
  if (!/^https?:\/\//i.test(s)) {
    throw new Error(`视频返回了无法识别的地址: ${s.slice(0, 180)}`);
  }

  const auth = { Authorization: `Bearer ${apiKey}` };
  try {
    const dataUrl = await urlToBase64(s, auth);
    const b64 = String(dataUrl || "").split(",").pop() || "";
    if (b64.length < 8000) {
      throw new Error(`带鉴权下载过短 len=${b64.length}`);
    }
    logger(`[Grok 视频] 带鉴权下载成功 size≈${Math.floor((b64.length * 3) / 4)}`);
    if (String(dataUrl).startsWith("data:image/") || String(dataUrl).startsWith("data:application/")) {
      return `data:video/mp4;base64,${b64}`;
    }
    return String(dataUrl);
  } catch (e: any) {
    throw new Error(`视频 content 需 Bearer 下载失败: ${e?.message || e}; url=${s.slice(0, 160)}`);
  }
};

const videoRequest = async (config: VideoConfig, model: VideoModel): Promise<string> => {
  const apiKey = getApiKey();
  const baseURL = normalizeBaseUrl(vendor.inputValues.baseUrl);

  // accept both {type,base64} and legacy shapes
  const imageRefs = (config.referenceList || [])
    .filter((r: any) => (r?.type ? r.type === "image" : !!r?.base64) && r?.type !== "video" && r?.type !== "audio")
    .map((r: any) => r.base64 || r.url || r.src)
    .filter(Boolean);
  const videoRefs = (config.referenceList || [])
    .filter((r: any) => r?.type === "video")
    .map((r: any) => r.base64 || r.url || r.src)
    .filter(Boolean);

  // legacy imageBase64 field used by older vendor versions
  const legacyImages = Array.isArray((config as any).imageBase64) ? (config as any).imageBase64 : [];
  for (const b of legacyImages) if (b && !imageRefs.includes(b)) imageRefs.push(b);

  const isV15 = /1\.5/i.test(model.modelName || "");
  let resolution = mapVideoResolution(config.resolution || "720p");
  // base grok-imagine-video: gateway/xAI often rejects 1080p
  if (!isV15 && resolution === "1080p") {
    logger(`[Grok 视频] 基础模型不支持 1080p，降级 720p`);
    resolution = "720p";
  }
  const duration = Number(config.duration) || 6;
  const aspectRatio = config.aspectRatio || "16:9";

  logger(
    `[Grok 视频] model=${model.modelName} duration=${duration} res=${resolution} ar=${aspectRatio} images=${imageRefs.length} videos=${videoRefs.length}`,
  );

  const modeFlat = (Array.isArray(config.mode) ? config.mode : [config.mode]).flat().map(String);
  // multi-ref only on 1.5 family; base model multi-ref is a common 400 cause
  const wantMultiRef = isV15 && imageRefs.length > 1;

  const buildBody = (opts: { res: string; multi: boolean; withAudio: boolean }) => {
    const body: any = {
      model: model.modelName,
      prompt: config.prompt || "",
      duration,
      aspect_ratio: aspectRatio,
      resolution: opts.res,
    };
    if (imageRefs.length >= 1) {
      body.image = { url: ensureDataUrl(imageRefs[0]) };
      // multi-reference only on 1.5 family; base model multi-ref -> 400 on many gateways
      if (opts.multi && imageRefs.length > 1) {
        body.reference_image_urls = imageRefs.slice(0, 4).map((b: string) => ensureDataUrl(b));
      }
    }
    if (videoRefs.length > 0) {
      const v = videoRefs[0];
      body.video = { url: String(v).startsWith("data:") || String(v).startsWith("http") ? v : ensureDataUrl(v, "video/mp4") };
    }
    if (opts.withAudio && typeof config.audio === "boolean") {
      body.audio = config.audio;
    }
    return body;
  };

  // progressive fallback: full -> no multi-ref -> lower res -> bare single image
  const attempts: { res: string; multi: boolean; withAudio: boolean; label: string }[] = [
    { res: resolution, multi: wantMultiRef, withAudio: true, label: "full" },
    { res: resolution, multi: false, withAudio: true, label: "single-image" },
    { res: resolution === "1080p" ? "720p" : resolution, multi: false, withAudio: false, label: "720p-or-same" },
    { res: "480p", multi: false, withAudio: false, label: "480p" },
  ];
  // de-dupe identical attempts
  const seen = new Set<string>();
  const uniqueAttempts = attempts.filter((a) => {
    const k = `${a.res}|${a.multi}|${a.withAudio}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });

  let createResp: any;
  let lastErr: any = null;
  for (const att of uniqueAttempts) {
    try {
      const body = buildBody(att);
      logger(`[Grok 视频] 提交 attempt=${att.label} res=${att.res} multi=${att.multi}`);
      createResp = await postJson(baseURL, "/videos/generations", body);
      lastErr = null;
      break;
    } catch (e: any) {
      lastErr = e;
      logger(`[Grok 视频] attempt=${att.label} 失败: ${e?.message || e}`);
    }
  }
  if (!createResp) {
    throw new Error(
      `视频提交失败(参数被上游拒绝，可改用 grok-imagine-video-1.5 或 480p/720p 单图): ${lastErr?.message || lastErr || "unknown"}`,
    );
  }

  const requestId =
    createResp?.request_id ||
    createResp?.requestId ||
    createResp?.id ||
    createResp?.data?.request_id ||
    createResp?.data?.id;

  const syncUrl = extractVideoUrl(createResp);
  if (syncUrl && !requestId) {
    logger(`[Grok 视频] 同步返回结果，开始转码`);
    return await downloadToDataUrl(syncUrl, apiKey, baseURL);
  }
  if (!requestId) {
    throw new Error(`视频任务提交失败：未返回 request_id。响应：${JSON.stringify(createResp).slice(0, 500)}`);
  }

  logger(`[Grok 视频] 任务已提交 request_id=${requestId}，开始轮询`);

  const pollResult = await pollTask(
    async () => {
      const statusResp = await getJson(baseURL, `/videos/${requestId}`);
      const status = String(statusResp?.status || statusResp?.data?.status || "").toLowerCase();
      const videoUrl = extractVideoUrl(statusResp);

      if (["failed", "error", "cancelled", "canceled", "expired"].includes(status)) {
        return {
          completed: true,
          error:
            statusResp?.error?.message ||
            statusResp?.error ||
            statusResp?.message ||
            statusResp?.data?.error ||
            `视频生成失败 status=${status}`,
        };
      }

      if (["done", "completed", "succeeded", "success"].includes(status) || (videoUrl && status === "done")) {
        const videoObj = statusResp?.video || statusResp?.data?.video || {};
        if (videoObj && videoObj.respect_moderation === false) {
          return { completed: true, error: "视频未通过内容审核 (respect_moderation=false)" };
        }
        if (!videoUrl) {
          return {
            completed: true,
            error: `视频生成完成但未返回 URL。响应片段: ${JSON.stringify(statusResp).slice(0, 400)}`,
          };
        }
        return { completed: true, data: videoUrl };
      }

      logger(`[Grok 视频] 生成中 status=${status || "pending"}`);
      return { completed: false };
    },
    4000,
    900000,
  );

  if (pollResult.error) throw new Error(String(pollResult.error));
  if (!pollResult.data) throw new Error("视频生成超时或无结果");
  logger(`[Grok 视频] 完成，下载并转 Base64: ${String(pollResult.data).slice(0, 120)}`);
  try {
    return await downloadToDataUrl(String(pollResult.data), apiKey, baseURL);
  } catch (e: any) {
    // last resort: return plain http URL so ai.ts can retry download
    if (/^https?:\/\//i.test(String(pollResult.data))) {
      logger(`[Grok 视频] 本地下载失败，回传 URL 交给上层: ${e?.message || e}`);
      return String(pollResult.data);
    }
    throw new Error(`视频下载失败(Invalid URL/下载错误): ${e?.message || e}; raw=${String(pollResult.data).slice(0, 180)}`);
  }
};

const ttsRequest = async (_config: TTSConfig, _model: TTSModel): Promise<string> => {
  return "";
};

const checkForUpdates = async (): Promise<{ hasUpdate: boolean; latestVersion: string; notice: string }> => {
  return {
    hasUpdate: false,
    latestVersion: "1.7",
    notice: "视频：基础模型限 480p/720p+单图；1.5 支持多图参考与 1080p；400 时自动降级重试",
  };
};

const updateVendor = async (): Promise<string> => {
  return "";
};

// ============================================================
// 导出
// ============================================================

exports.vendor = vendor;
exports.textRequest = textRequest;
exports.imageRequest = imageRequest;
exports.videoRequest = videoRequest;
exports.ttsRequest = ttsRequest;
exports.checkForUpdates = checkForUpdates;
exports.updateVendor = updateVendor;

export {};
