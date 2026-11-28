// Copies the pdf.js worker matching the installed react-pdf into public/ so it is served as a plain static file.
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
const require = createRequire(import.meta.url);
const reactPdf = dirname(require.resolve("react-pdf/package.json"));
const candidates = [join(reactPdf, "node_modules/pdfjs-dist/build/pdf.worker.min.mjs"), join(dirname(require.resolve("pdfjs-dist/package.json")), "build/pdf.worker.min.mjs")];
const src = candidates.find(existsSync);
if (!src) throw new Error("pdf.worker.min.mjs not found; run npm install");
mkdirSync("public", { recursive: true });
copyFileSync(src, "public/pdf.worker.min.mjs");
console.log("copied pdf worker from", src);
