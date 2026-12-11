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
    generateBundle() {
      // The sitemap and robots file share the same resolved origin as the
      // page metadata, so a custom deployment domain stays consistent.
      this.emitFile({
        type: "asset",
        fileName: "sitemap.xml",
        source: [
          '<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
          "  <url>",
          `    <loc>${siteUrl}/</loc>`,
          "  </url>",
          "</urlset>",
          "",
        ].join("\n"),
      });
      this.emitFile({
        type: "asset",
        fileName: "robots.txt",
        source: ["User-agent: *", "Allow: /", "", `Sitemap: ${siteUrl}/sitemap.xml`, ""].join(
          "\n"
        ),
      });
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  return {
    // A GitHub Pages project site is served from /<repository>/, so the deployed
    // build sets VITE_BASE_PATH. Local development and a root deploy stay at "/".
    base: env.VITE_BASE_PATH || "/",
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
