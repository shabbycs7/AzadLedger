// Puts Azad Ledger Agent on Vercel, always on the same link. Started by deploy_to_vercel.bat
import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { createInterface } from "node:readline/promises";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PROJECT = "azad-ledger";
const LIVE = process.env.LIVE_SITE ?? "https://azad-ledger.vercel.app";
const SAVED = join(HERE, "KEEP_PRIVATE.json");
const cli = join(HERE, "node_modules", "vercel", "dist", "vc.js");
const whole = existsSync(join(HERE, "..", "backend", "app")); // started inside the full project
const upload = whole ? join(HERE, "upload") : HERE;
const stop = (m) => { console.log("\n  " + m); process.exit(1); };
const ask = async (q) => { const r = createInterface({ input: process.stdin, output: process.stdout }); const a = await r.question(q); r.close(); return a.trim(); };
const vercel = (...a) => spawnSync(process.execPath, [cli, ...a], { cwd: upload, encoding: "utf8" });

console.log("\n  PUT AZAD LEDGER AGENT ON VERCEL\n  The dashboards open without a password, but a visitor sees only the shared cases and what that visitor entered.\n  Everything that other people entered is shown only to you, after you sign in as the owner.\n");

console.log("[1 of 4] Preparing the project...");
if (whole) {
  const root = join(HERE, "..");
  const front = join(root, "frontend");
  const vite = join(front, "node_modules", "vite", "bin", "vite.js");
  if (!existsSync(vite)) {
    console.log("  Getting the parts of the website. A minute or two...");
    spawnSync("npm ci --no-fund --no-audit --loglevel=error", { cwd: front, shell: true, stdio: "inherit" });
    if (!existsSync(vite)) stop("The website parts could not be installed. Check the internet and start this file again.");
  }
  rmSync(upload, { recursive: true, force: true });
  mkdirSync(join(upload, "models"), { recursive: true });
  cpSync(join(HERE, "api"), join(upload, "api"), { recursive: true });
  for (const f of ["vercel.json", "requirements.txt", ".python-version", "start.sql"]) copyFileSync(join(HERE, f), join(upload, f));
  cpSync(join(root, "backend", "app"), join(upload, "app"), { recursive: true, filter: (p) => basename(p) !== "__pycache__" });
  cpSync(join(root, "backend", "models", "ocr"), join(upload, "models", "ocr"), { recursive: true });
  mkdirSync(join(upload, "models", "speech"), { recursive: true });
  copyFileSync(join(root, "backend", "models", "speech", "urdu_words.txt"), join(upload, "models", "speech", "urdu_words.txt")); // repairs words that were read from a photo
  cpSync(join(root, "backend", "demo_data"), join(upload, "demo_data"), { recursive: true });
  const r = spawnSync(process.execPath, [vite, "build", "--outDir", join(upload, "public"), "--emptyOutDir"], { cwd: front, encoding: "utf8" });
  if (r.status || !existsSync(join(upload, "public", "index.html"))) { console.log(r.stdout, r.stderr); stop("The website could not be prepared. Send me a photo of this window."); }
}
if (!existsSync(cli)) {
  console.log("  Getting the Vercel tool. About a minute...");
  if (!existsSync(join(HERE, "package.json"))) writeFileSync(join(HERE, "package.json"), '{ "private": true }\n');
  spawnSync("npm install vercel@69 --no-save --no-fund --no-audit --loglevel=error", { cwd: HERE, shell: true, stdio: "inherit" });
  if (!existsSync(cli)) stop("The Vercel tool could not be installed. Check the internet and start this file again.");
}

console.log("[2 of 4] Signing in to Vercel...");
const login = () => { console.log("  A page opens in your browser. Sign in there and allow it, then come back to this window.\n"); spawnSync(process.execPath, [cli, "login"], { cwd: upload, stdio: "inherit" }); };
if (vercel("whoami").status) { login(); if (vercel("whoami").status) stop("You are not signed in yet. Start this file again."); }
while (vercel("project", "inspect", PROJECT).status) {
  console.log(`\n  The project "${PROJECT}" was not found in the Vercel account you are signed in to.`);
  if ((await ask("  Type S to sign in with the account that has it, or X to stop: ")).toLowerCase() !== "s") stop("Stopped. The link was not changed.");
  vercel("logout");
  login();
}

console.log("[3 of 4] Finding the online database...");
let first = null; // the same file in the older folder
if (!existsSync(SAVED)) {
  const inside = (d) => { try { return readdirSync(d, { withFileTypes: true }).filter((x) => x.isDirectory()).map((x) => join(d, x.name)); } catch { return []; } };
  // the file is in the folder that was used the last time; if there are several, the newest one has today's owner login
  const near = [...new Set([join(homedir(), "Downloads"), join(homedir(), "Desktop"), join(HERE, "..", ".."), join(HERE, "..", "..", "..")])].flatMap(inside);
  const old = [...near, ...near.filter((d) => /azad|ledger/i.test(d)).flatMap(inside)].flatMap((d) => [join(d, "KEEP_PRIVATE.json"), join(d, "vercel", "KEEP_PRIVATE.json")]).filter((f) => existsSync(f)).sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
  if (old) { first = old; copyFileSync(old, SAVED); console.log("  The same database as before is used, so the cases on the link stay."); }
}
let s = existsSync(SAVED) ? JSON.parse(readFileSync(SAVED, "utf8")) : null;
if (!s) {
  console.log("  The database file from the last time (KEEP_PRIVATE.json) was not found. A new one starts with the invented cases only.");
  if ((await ask("  Type Y to make a new one, or X to stop and copy that file into this folder first: ")).toLowerCase() !== "y") stop("Stopped. The link was not changed.");
  let db = null;
  try {
    const r = await fetch("https://neon.new/api/v1/database", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ref: "azad-ledger-agent" }), signal: AbortSignal.timeout(45000) });
    if (r.ok) db = await r.json();
  } catch { /* asked for by hand below */ }
  if (!db?.connection_string) {
    console.log("  It did not work by itself. Open https://neon.com, sign up free, create a project and copy its connection string.");
    db = { connection_string: await ask("  Paste it here (it starts with postgresql://): ") };
  }
  if (!/^postgres(ql)?:\/\//.test(db.connection_string)) stop("That is not a connection string. Start this file again.");
  const demo = readFileSync(join(HERE, "start.key"), "utf8").trim(); // the invented cases were locked with this key; new entries use your own
  s = { DATABASE_URL: db.connection_string, SECRET_KEY: randomBytes(48).toString("base64url"), DATA_ENCRYPTION_KEY: randomBytes(32).toString("base64").replaceAll("+", "-").replaceAll("/", "_") + "," + demo, keep_database_forever: db.claim_url ?? null };
  writeFileSync(SAVED, JSON.stringify(s, null, 2));
}

if (!s.OWNER_PASSWORD) { // your own account; the password is made here, on your computer, and is not in the project
  const letters = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";
  const pick = () => { for (;;) { const b = randomBytes(1)[0]; if (b < 248) return letters[b % 31]; } };
  s.OWNER_EMAIL = "owner@azad-ledger.app";
  s.OWNER_PASSWORD = [0, 1, 2, 3].map(() => Array.from({ length: 5 }, pick).join("")).join("-");
  for (const f of [SAVED, first]) if (f) writeFileSync(f, JSON.stringify(s, null, 2)); // so that the next version finds the same password
}

const wanted = join(HERE, "NEW_OWNER_LOGIN.txt"); // line 1: email, line 2: password. Used once, kept only in KEEP_PRIVATE.json, then deleted
if (existsSync(wanted)) {
  const [email, password] = readFileSync(wanted, "utf8").split(/\r?\n/).map((x) => x.trim());
  if (!/^\S+@\S+\.\S+$/.test(email ?? "") || (password ?? "").length < 8) stop("NEW_OWNER_LOGIN.txt needs an email on line 1 and a password of at least 8 letters on line 2.");
  s.OWNER_EMAIL = email;
  s.OWNER_PASSWORD = password;
  for (const f of [SAVED, first]) if (f) writeFileSync(f, JSON.stringify(s, null, 2));
  rmSync(wanted);
  console.log("  The owner's login was changed.");
}

console.log("[4 of 4] Sending the project to Vercel. This takes 1 to 6 minutes. Please wait...\n");
const env = ["DATABASE_URL", "SECRET_KEY", "DATA_ENCRYPTION_KEY", "OWNER_EMAIL", "OWNER_PASSWORD"].flatMap((k) => ["--env", `${k}=${s[k]}`]);
let out = "";
const code = await new Promise((done) => {
  const p = spawn(process.execPath, [cli, "deploy", "--prod", "--yes", "--project", PROJECT, ...env], { cwd: upload, stdio: ["inherit", "pipe", "pipe"] });
  for (const c of [p.stdout, p.stderr]) c.on("data", (d) => { out += d; process.stdout.write(d); });
  p.on("close", done);
});
writeFileSync(join(HERE, "last_message.txt"), out);
if (code) stop("Vercel reported a problem. The link still shows the version from before.\n  Send me a photo of this window, or the file last_message.txt");

console.log("\n  Testing the link...");
let good = false;
for (let i = 0; i < 12 && !good; i++) {
  try {
    const r = await fetch(LIVE + "/api/health", { signal: AbortSignal.timeout(120000) });
    good = r.ok && (await r.json()).status === "ok" && (await fetch(LIVE + "/api/cases")).ok;
  } catch { /* not ready yet */ }
  if (!good) await new Promise((r) => setTimeout(r, 5000));
}
if (!good) stop("The project was sent, but the link does not answer yet. Open it again in two minutes:\n  " + LIVE);
writeFileSync(join(HERE, "MY_LINK.txt"), LIVE + "\n");
console.log(`
  ============================================================
  YOUR LINK:   ${LIVE}
  ============================================================
  It works, and it stays online when this computer is off.

  YOUR OWNER ACCOUNT (open ${LIVE}/staff/owner)
    Email:     ${s.OWNER_EMAIL}
    Password:  ${s.OWNER_PASSWORD}
  Only this account sees what other people entered. Do not share it.
  It is saved in vercel\\KEEP_PRIVATE.json. Keep a copy of that file in a safe place:
  without it nobody can open the cases again, not even you.
`);
if (s.keep_database_forever) console.log(`  IMPORTANT: the free database is deleted 72 hours after it was made, unless you keep it.
  If you have not done it yet, open this page, sign in and claim it:
  ${s.keep_database_forever}\n`);
if (process.platform === "win32") spawnSync(`start "" "${LIVE}"`, { shell: true });
