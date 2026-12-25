// Retake the two pictures of the dashboard from the real page, street map included:
//   node scripts/page_images.mjs
import { writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { launch, serve } from "../tests/chrome.mjs";

const file = (path) => fileURLToPath(new URL(`../${path}`, import.meta.url));

// Shared links show a small wide picture, so this keeps only the title, the result and the map.
const SHARE_LAYOUT = `
  header, footer, #status, main > section:not(.intro, #shortlist), #shortlist > :not(.map-layout),
  .area-panel, #map ~ *, .lead, #headline-detail, .recommendation a, .leaflet-control-zoom {
    display: none;
  }
  main { display: grid; grid-template-columns: 590px 610px; max-width: none; padding: 0; }
  .intro { display: flex; flex-direction: column; justify-content: center; align-items: start; }
  .intro { gap: 36px; height: 630px; padding: 0 44px 0 56px; }
  .context { font-size: 18px; }
  h1 { font-size: 56px; margin: 12px 0 0; }
  .recommendation h2 { font-size: 27px; margin: 0; }
  #shortlist { padding: 0; }
  .map-layout { display: block; }
  .map-panel { padding: 0; border-radius: 0; }
  #map { height: 630px; border-radius: 0; }`;

const site = await serve(file("site")),
  browser = await launch();
async function picture(size, path, layout) {
  const page = await browser.open(site.url, size);
  await page.until(() => document.getElementById("status").textContent.startsWith("Data loaded"));
  if (layout) {
    await page.run((css) => {
      document.head.append(Object.assign(document.createElement("style"), { textContent: css }));
      window.dispatchEvent(new Event("resize"));
      // The map notices its new size on the next frame. Then it can fit the squares again.
      return new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }, layout);
    await page.choose("list", "all");
  }
  await page.until(() => {
    const tiles = [...document.querySelectorAll(".leaflet-tile")],
      shown = (tile) => tile.matches(".leaflet-tile-loaded") && tile.style.opacity === "1";
    return tiles.length && tiles.every(shown);
  });
  await writeFile(file(path), await page.screenshot());
  console.log(path);
}
try {
  await picture({ width: 1200, height: 630 }, "site/share.jpg", SHARE_LAYOUT);
  await picture({ width: 1440, height: 1350 }, "evidence/platforms/dashboard-desktop.jpg");
} finally {
  await browser.close();
  site.close();
}
