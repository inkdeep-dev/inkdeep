import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";

// Social crawlers do not resolve relative URLs, so the canonical URL and the
// social image need an absolute origin at build time. Set VITE_SITE_URL when
// deploying somewhere other than the GitHub Pages project site.
const DEFAULT_SITE_URL = "https://inkdeep-dev.github.io/inkdeep";

function siteMetadataPlugin(env: Record<string, string>): Plugin {
  const siteUrl = (env.VITE_SITE_URL || DEFAULT_SITE_URL).replace(/\/+$/, "");
  return {
    name: "inkdeep-site-metadata",
    transformIndexHtml: {
      order: "pre",
      handler: html => html.replaceAll("%SITE_URL%", siteUrl),
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  return {
    server: {
      host: "127.0.0.1",
      port: 8080,
      proxy: {
        "/api": {
          target: "http://127.0.0.1:8000",
          changeOrigin: true,
        },
      },
    },
    plugins: [react(), siteMetadataPlugin(env)],
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
  };
});
