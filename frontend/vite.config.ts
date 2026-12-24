import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import type { Plugin } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";
import { defineConfig } from "vitest/config";

/** The libraries that end up in the page, with their licenses, for packaging/licenses.py. */
function uiLicenses(): Plugin {
  return {
    name: "ui-licenses",
    apply: "build",
    generateBundle(_, bundle) {
      // Tailwind writes CSS, so no module in the bundle shows that it is there.
      const folders = new Map([["tailwindcss", join(import.meta.dirname, "node_modules/tailwindcss")]]);
      for (const file of Object.values(bundle)) {
        if (file.type !== "chunk") continue;
        for (const id of file.moduleIds) {
          const found = /^(.*[\\/]node_modules[\\/]((?:@[^\\/]+[\\/])?[^\\/]+))[\\/]/.exec(
            id.replace(/^\0/, ""),
          );
          if (found) folders.set(found[2].replace("\\", "/"), found[1]);
        }
      }
      const packages = [...folders].sort().map(([name, folder]) => {
        const { version, license } = JSON.parse(readFileSync(join(folder, "package.json"), "utf-8"));
        const file = readdirSync(folder).find((entry) => /^licen[sc]e/i.test(entry));
        return { name, version, license, text: file ? readFileSync(join(folder, file), "utf-8") : "" };
      });
      const out = join(import.meta.dirname, "../build/packaging");
      mkdirSync(out, { recursive: true });
      writeFileSync(join(out, "ui-packages.json"), JSON.stringify(packages, null, 2));
    },
  };
}

export default defineConfig({
  // One self-contained index.html: pywebview loads it as an HTML string, no local web server.
  plugins: [tailwindcss(), svelte(), viteSingleFile(), uiLicenses()],
  // WebView2 is always a recent Chromium: keep modern CSS such as light-dark() as it is written.
  build: { target: "chrome130", cssTarget: "chrome130" },
  server: { port: 5173, strictPort: true },
  test: {
    include: ["src/**/*.test.ts"],
    environment: "node",
  },
});
