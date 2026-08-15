/**
 * Temporarily strip deps that break headless Windows install for MoneyPrinterTurbo.
 * - Electron desktop packages (not needed for /toonflow-app web serve)
 * - sqlite3 native module (app uses better-sqlite3 via knex)
 */
const fs = require("fs");
const path = require("path");

const pkgPath = path.resolve(process.cwd(), "package.json");
const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
const drop = [
  "custom-electron-titlebar",
  "electron",
  "electron-builder",
  "electron-rebuild",
  "electronmon",
  "sqlite3",
];

for (const section of ["dependencies", "devDependencies", "optionalDependencies"]) {
  if (!pkg[section]) continue;
  for (const name of drop) {
    if (pkg[section][name] !== undefined) {
      delete pkg[section][name];
    }
  }
}

fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + "\n", "utf8");
console.log("stripped:", drop.join(", "));
