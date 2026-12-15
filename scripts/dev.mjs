import { spawn } from "node:child_process";
import path from "node:path";
import process from "node:process";

const rootDir = process.cwd();
const isWindows = process.platform === "win32";

const pythonUvicorn = isWindows
  ? path.join(rootDir, "venv", "Scripts", "uvicorn.exe")
  : path.join(rootDir, "venv", "bin", "uvicorn");

const children = [];
let shuttingDown = false;

function startProcess(name, command, args, options = {}) {
  const child = spawn(command, args, {
    cwd: rootDir,
    stdio: "inherit",
    ...options,
  });

  child.on("exit", (code) => {
    if (!shuttingDown) {
      console.log(`[${name}] exited with code ${code ?? 0}`);
      shutdown(code ?? 0);
    }
  });

  child.on("error", (err) => {
    console.error(`[${name}] failed to start: ${err.message}`);
    shutdown(1);
  });

  children.push(child);
  return child;
}

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;

  for (const child of children) {
    if (!child.killed) {
      child.kill("SIGINT");
    }
  }
  process.exit(exitCode);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

console.log("Starting Nexus Chatbot (FastAPI backend + React frontend)...");
startProcess("backend", pythonUvicorn, ["app.main:app", "--reload"]);
startProcess(
  "frontend",
  isWindows ? "npm.cmd" : "npm",
  ["--prefix", "frontend", "run", "dev"]
);
