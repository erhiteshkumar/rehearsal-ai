import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));

export default {
  allowedDevOrigins: ["127.0.0.1"],
  turbopack: { root },
  outputFileTracingRoot: root,
};
