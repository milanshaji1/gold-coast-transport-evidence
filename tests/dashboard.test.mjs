import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { after, before, describe, test } from "node:test";
import { CHROME, launch, serve } from "./chrome.mjs";

const SITE = fileURLToPath(new URL("../site", import.meta.url));
const TILES = "*tile.openstreetmap.org*"; // Tests never load street map images.
const PHONE = { width: 375, height: 812, touch: true };

describe("dashboard in Chrome", { skip: !CHROME && !process.env.CI && "Chrome not found" }, () => {
  let site, browser;
  before(async () => {
    site = await serve(SITE);
    browser = await launch();
  });
  after(async () => {
    await browser?.close();
    site?.close();
  });

  async function open({ query = "", block = [], ...size } = {}) {
    const page = await browser.open(site.url + query, { ...size, block: [TILES, ...block] });
    await page.until(() => !document.getElementById("status").textContent.includes("Loading"));
    return page;
  }
  const tableRows = (page) =>
    page.run(() => document.querySelectorAll("#shortlist-rows tr").length);
  // Every square drawn on the map. It is out of view if its centre is off the map or under a
  // button. The ring around a selected neighbour may cover it.
  const squares = (page) =>
    page.run(() => {
      document.getElementById("map").scrollIntoView({ behavior: "instant", block: "center" });
      return [...document.querySelectorAll("#map .square")].map((path) => {
        const { left, top, width, height } = path.getBoundingClientRect(),
          x = left + width / 2,
          y = top + height / 2;
        return {
          x,
          y,
          width,
          inView: Boolean(document.elementFromPoint(x, y)?.matches(".square")),
          selected: path.classList.contains("selected"),
        };
      });
    });
  const mapCentre = (page) =>
    page.run(() => {
      const { left, top, width, height } = document.getElementById("map").getBoundingClientRect();
      return { x: left + width / 2, y: top + height / 2 };
    });
  async function assertSelectedAt(page, { x, y }) {
    const square = (await squares(page)).find((s) => s.selected),
      reach = square.width / 2;
    assert.ok(Math.abs(square.x - x) < reach && Math.abs(square.y - y) < reach);
  }

  test("every section is filled in from the data", async () => {
    const page = await open();
    assert.match(await page.text("#status"), /^Data loaded/);
    const empty = await page.run(() =>
      [...document.querySelectorAll("main [id]")]
        .filter((e) => !e.matches("select") && !e.textContent.trim())
        .map((e) => e.id),
    );
    assert.deepEqual(empty, []);
    const text = await page.run(() => document.body.textContent);
    assert.doesNotMatch(text, /undefined|NaN|\[object/);
    assert.equal(await tableRows(page), 20);
    assert.equal((await squares(page)).length, 20);
    assert.doesNotMatch(await page.text(".map-panel"), /two fingers/);
    assert.deepEqual(page.errors, []);
  });

  test("the text and tables still work when the map can't load", async () => {
    const page = await open({ block: ["*leaflet*.js*"] });
    assert.match(await page.text("#status"), /^Data loaded/);
    assert.match(await page.text("#map"), /map could not be loaded/);
    assert.equal(await tableRows(page), 20);
    assert.match(await page.text("#totals"), /8,142/);
    await page.choose("list", "council");
    assert.match(await page.text("#capture-summary"), /40 \/ 384[^]*13 squares tie/);
    await page.run(() => document.querySelectorAll("button[data-cell]")[4].click());
    assert.match(await page.text("#area-detail"), /^Rank 5 /);
  });

  test("the map works without the city outline", async () => {
    const page = await open({ block: ["*boundary.geojson*"] });
    assert.match(await page.text("#status"), /^Data loaded/);
    assert.equal(await tableRows(page), 20);
    assert.equal((await squares(page)).filter((s) => s.inView).length, 20);
  });

  test("crash points are only downloaded when someone asks for them", async () => {
    const page = await open(),
      asked = () => page.requests.filter((url) => url.includes("clusters.geojson")).length;
    assert.equal(asked(), 0);
    await page.choose("cluster", "all");
    await page.until(() => document.querySelector("#map canvas"));
    await page.choose("cluster", "-1");
    assert.equal(asked(), 1);

    const broken = await open({ block: ["*clusters.geojson*"] });
    await broken.choose("cluster", "all");
    await broken.until(() =>
      document.getElementById("points-note").textContent.includes("could not be loaded"),
    );
    assert.equal(await tableRows(broken), 20);
  });

  for (const size of [{ width: 1280, height: 900 }, { width: 860, height: 900 }, PHONE])
    test(`every listed square can be seen on the map at ${size.width} px`, async () => {
      const page = await open(size);
      for (const list of ["all", "council", "state"])
        for (const k of ["10", "20", "40"]) {
          await page.choose("budget", k);
          await page.choose("list", list);
          const drawn = await squares(page);
          assert.equal(drawn.length, Number(k));
          assert.equal(drawn.filter((s) => !s.inView).length, 0, `not in view: ${list}, top ${k}`);
        }
    });

  test("swiping over the map scrolls the page on a phone", async () => {
    const page = await open(PHONE);
    assert.match(await page.text(".map-panel"), /two fingers/);
    await squares(page); // Scrolls the map to the middle of the screen.
    const { x, y } = await mapCentre(page),
      start = await page.run(() => scrollY);
    await page.swipe(x, y, -250);
    await page.until((start) => scrollY > start + 150, start);
  });

  test("on a phone the first tap zooms in and the next one selects", async () => {
    const page = await open(PHONE);
    const small = await squares(page),
      target = small.find((s) => !s.selected);
    assert.ok(small.every((s) => s.width < 24));
    const rank = () => page.run(() => document.getElementById("area").selectedIndex);
    await page.tap(target.x, target.y);
    await page.until(
      () => document.querySelector("#map .square").getBoundingClientRect().width > 44,
    );
    await page.until(() => !document.querySelector(".leaflet-zoom-anim"));
    assert.equal(await rank(), 0);
    // The square that was tapped is now in the middle of the map.
    const middle = await mapCentre(page);
    await page.tap(middle.x, middle.y);
    await page.until(() => document.getElementById("area").selectedIndex > 0);
    await assertSelectedAt(page, middle);
  });

  test("a mouse click selects a square straight away", async () => {
    const page = await open();
    const target = (await squares(page)).find((s) => !s.selected);
    await page.click(target.x, target.y);
    await assertSelectedAt(page, target);
  });

  test("Tab goes from the map to its zoom buttons, not through every square", async () => {
    const page = await open();
    await page.run(() => document.getElementById("map").focus());
    await page.press("Tab");
    assert.equal(await page.run(() => document.activeElement.ariaLabel), "Zoom in");
  });

  test("a square's label and colour say who manages the road", async () => {
    const page = await open();
    const target = (await squares(page)).find((s) => s.selected);
    await page.run(
      ({ x, y }) =>
        document
          .elementFromPoint(x, y)
          .dispatchEvent(new MouseEvent("mouseover", { bubbles: true, clientX: x, clientY: y })),
      target,
    );
    assert.match(await page.text(".leaflet-tooltip"), /^1\. .+ \(State-controlled \(TMR\)\)$/);
    const [fill, legend] = await page.run(() => [
      getComputedStyle(document.querySelector("#map .selected")).fill,
      getComputedStyle(document.querySelector(".legend .state")).backgroundColor,
    ]);
    assert.equal(fill, legend);
  });

  test("the picture for shared links is the size its tags say", async () => {
    const page = await open();
    const size = await page.run(async () => {
      const picture = Object.assign(new Image(), { src: "share.jpg" });
      await picture.decode();
      return [picture.naturalWidth, picture.naturalHeight];
    });
    assert.deepEqual(size, [1200, 630]);
  });

  test("the page never scrolls sideways", async () => {
    for (const width of [320, 390, 768, 1440]) {
      const page = await open({ width, height: 900 });
      assert.equal(await page.run(() => document.documentElement.scrollWidth), width);
    }
  });
});
