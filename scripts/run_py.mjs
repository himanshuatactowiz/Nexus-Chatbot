import { spawnSync } from "node:child_process";
import path from "node:path";
import process from "node:process";

const rootDir = process.cwd();
const isWindows = process.platform === "win32";
const pythonExe = isWindows
  ? path.join(rootDir, "venv", "Scripts", "python.exe")
  : path.join(rootDir, "venv", "bin", "python");

const args = process.argv.slice(2);
const result = spawnSync(pythonExe, args, {
  cwd: rootDir,
  stdio: "inherit",
});

process.exit(result.status ?? 1);
