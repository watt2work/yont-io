/* Use the portal's locked Playwright dependency. Trust only the local gateway's SPKI. */
const { chromium } = require("../../web/node_modules/playwright");
const { X509Certificate, createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");

async function main() {
  const cert = new X509Certificate(readFileSync(join(process.env.EDGE_PKI, "ingress.crt")));
  const spki = cert.publicKey.export({ format: "der", type: "spki" });
  const pinned = createHash("sha256").update(spki).digest("base64");
  const browser = await chromium.launch({
    executablePath: process.env.YONT_IO_CHROME_PATH || undefined,
    args: [`--ignore-certificate-errors-spki-list=${pinned}`],
  });
  try {
    const page = await browser.newPage();
    const origin = process.env.YONT_IO_PUBLIC_ORIGIN;
    let pkce = "";
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.pathname.endsWith("/protocol/openid-connect/auth")) {
        pkce = url.searchParams.get("code_challenge_method");
        if ((url.searchParams.get("code_challenge") || "").length < 43) throw new Error("Missing PKCE");
      }
    });
    await page.goto(origin + "/api/v1/session/oidc");
    await page.locator("#username").fill(process.env.OIDC_DRILL_USER);
    await page.locator("#password").fill(process.env.OIDC_DRILL_PASSWORD);
    await page.locator("#kc-login").click();
    await page.waitForURL(origin + "/", { timeout: 20000 });
    const session = await page.evaluate(async () => {
      const response = await fetch("/api/v1/session");
      return { status: response.status, body: await response.json() };
    });
    const { roles, sites } = session.body;
    if (pkce !== "S256" || session.status !== 200 || !roles.includes("fde") || !sites.includes("hes-a"))
      throw new Error("Role/site/session verification failed: " + JSON.stringify({ roles, sites, pkce, status: session.status }));
    const siteReads = await page.evaluate(async () => ({
      grantedSite: (await fetch("/api/v1/events?site_id=hes-a")).status,
      otherSite: (await fetch("/api/v1/events?site_id=hes-b")).status,
    }));
    if (siteReads.grantedSite !== 200 || siteReads.otherSite !== 403) throw new Error("OIDC site isolation failed");
    const cookie = (await page.context().cookies()).find((value) => value.name === "yont_io_oidc-drill");
    if (!cookie || !cookie.secure || !cookie.httpOnly || cookie.sameSite !== "Lax")
      throw new Error("Unexpected cookie scope");
    const signout = await page.evaluate(async () => {
      const out = await fetch("/api/v1/session/logout", { method: "POST" });
      const after = await fetch("/api/v1/session");
      return { logout: out.status, after: after.status };
    });
    if (signout.after !== 401) throw new Error("Logout did not revoke session");
    console.log(JSON.stringify({ issuer: process.env.YONT_IO_OIDC_ISSUER, pkce, roles, sites, ...siteReads,
      cookie: { secure: cookie.secure, httpOnly: cookie.httpOnly, sameSite: cookie.sameSite }, ...signout }));
  } finally {
    await browser.close();
  }
}

main().catch((error) => { console.error(error.message); process.exitCode = 1; });
